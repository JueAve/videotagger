"""FastAPI-Anwendung: JSON-API und statisches Frontend."""
from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
import threading
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Iterator

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, csvimport, cutting, database as db, folders, i18n, library, playlist, search as searching, sqlconsole, tagging
from .config import Config
from .dbbackup import BackupScheduler
from .errors import AppError
from .paths import long_path
from .scanner import Scanner
from .security import LocalOnlyMiddleware
from .streaming import StreamRegistry
from .video import DIRECT, delivery_mode, ffmpeg_stream_args

log = logging.getLogger("videotagger")

PACKAGE_DIR = Path(__file__).parent
STATIC_DIR = PACKAGE_DIR / "static"


def code_fingerprint() -> str:
    """Kurzer Prüfwert über Programmcode und Frontend-Dateien.

    Unterscheidet zwei Stände mit gleicher Versionsnummer (z. B. nach ``git pull``), damit ein
    neuer Start erkennt, dass noch ein älterer VideoTagger läuft.
    """
    h = hashlib.sha256()
    files = sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    for path in files:
        h.update(path.relative_to(PACKAGE_DIR).as_posix().encode())
        h.update(path.read_bytes())
    return h.hexdigest()[:12]


class FrontendFiles(StaticFiles):
    """Statische Dateien, die der Browser bei jedem Aufruf neu prüft (ETag).

    Ohne Cache-Control nimmt der Browser CSS und JS sonst eine Zeit lang ungeprüft aus dem
    Cache, und nach einem Update sieht man noch das alte Aussehen.
    """

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


# ----- Anfrage-Modelle ------------------------------------------------------
class FolderIn(BaseModel):
    path: str


class FolderPatch(BaseModel):
    enabled: bool | None = None
    path: str | None = None


class FolderDelete(BaseModel):
    delete_videos: bool = False


class TagIn(BaseModel):
    name: str
    description: str | None = None


class TagPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    merge: bool = False


class VideoTagsIn(BaseModel):
    tag_ids: list[int] = Field(default_factory=list)


class BulkTagsIn(BaseModel):
    video_ids: list[int]
    add: list[int] = Field(default_factory=list)
    remove: list[int] = Field(default_factory=list)


class RatingIn(BaseModel):
    rating: int | None = None


class StreamStop(BaseModel):
    tab: str


class VideoDelete(BaseModel):
    tab: str = "default"
    # True: nur den Datenbankeintrag entfernen, die Datei bleibt unverändert liegen
    keep_file: bool = False
    # True: Datei endgültig löschen, wie in der Rückfrage bestätigt. Wirkt nur, wenn es auch in den
    # Einstellungen eingeschaltet ist, sonst kommt die Datei in den Papierkorb
    permanent: bool = False


class ReviewIn(BaseModel):
    video_id: int
    missing_id: int


class DashboardFilterIn(BaseModel):
    tagged: bool | None = None
    rated: bool | None = None


class SettingsIn(BaseModel):
    extensions: list[str] | None = None
    scan_on_start: bool | None = None
    cut_backup: bool | None = None
    cut_trash: bool | None = None
    # Wird nicht gespeichert, gilt nur bis zum Beenden von VideoTagger
    delete_permanently: bool | None = None
    theme: str | None = None
    # „auto“ oder eine installierte Sprache (Datei in locales/)
    language: str | None = None
    # Nur die übergebenen Haken werden geändert
    dashboard_filter: DashboardFilterIn | None = None


class CutIn(BaseModel):
    # Zu entfernende Bereiche als [Start, Ende] in Sekunden
    remove: list[tuple[float, float]] = Field(default_factory=list, max_length=200)
    # None: Einstellung „cut_backup“ verwenden
    backup: bool | None = None
    # None: Einstellung „cut_trash“ verwenden
    trash: bool | None = None
    tab: str = "default"


class Empty(BaseModel):
    pass


class SqlIn(BaseModel):
    query: str


class SqlSaveIn(BaseModel):
    name: str
    query: str
    # True: eine vorhandene Abfrage gleichen Namens ersetzen
    overwrite: bool = False


class SqlExportIn(BaseModel):
    query: str
    format: str = "m3u"


class CsvImportIn(BaseModel):
    # Dateiinhalt Base64-kodiert, weil schreibende Anfragen nur als JSON erlaubt sind
    content: str
    # „replace“: Tags und Bewertung wie in der CSV, „add“: nur ergänzen
    mode: str = "replace"
    # Ordner der CSV → Ordner auf diesem Rechner (CSV von einem anderen Rechner)
    folders: dict[str, str] = Field(default_factory=dict)


def create_app(cfg: Config) -> FastAPI:
    db.init_db(cfg.database)
    scanner = Scanner(cfg.database, lambda: cfg.ffprobe)
    streams = StreamRegistry()
    backups = BackupScheduler(cfg.database)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        missing = [n for n, p in (("ffmpeg", cfg.ffmpeg), ("ffprobe", cfg.ffprobe)) if not p]
        if missing:
            log.warning("Nicht gefunden: %s. Bitte installieren oder Pfad in config.json angeben.",
                        ", ".join(missing))
        conn = db.connect(cfg.database)
        try:
            if db.get_setting(conn, "scan_on_start"):
                log.info("Automatischer Scan beim Programmstart")
                scanner.start()
        finally:
            conn.close()
        backups.start()
        yield
        backups.stop()
        scanner.cancel()
        streams.stop_all()

    fingerprint = code_fingerprint()
    app = FastAPI(title="VideoTagger", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(LocalOnlyMiddleware, port=cfg.port)
    # Zuletzt hinzugefügt läuft zuerst: auch Ablehnungen der Sicherheitsprüfung sind übersetzt
    app.add_middleware(i18n.LanguageMiddleware, setting=lambda: app.state.language)
    with closing(db.connect(cfg.database)) as conn:
        app.state.language = db.get_setting(conn, "language")
    app.state.cfg = cfg
    app.state.scanner = scanner
    app.state.streams = streams
    # Löschen ohne Papierkorb: aus Sicherheitsgründen nur im Speicher, nie in der Datenbank.
    # Nach jedem Start gilt wieder der Papierkorb.
    app.state.delete_permanently = False

    def get_conn() -> Iterator[sqlite3.Connection]:
        conn = db.connect(cfg.database)
        try:
            yield conn
        finally:
            conn.close()

    Conn = Depends(get_conn)

    @app.exception_handler(AppError)
    async def app_error(req: Request, exc: AppError):
        if req.url.path.endswith("/stream") or exc.status >= 500:
            log.warning("%s %s -> %s: %s", req.method, req.url.path, exc.status, exc.log_message)
        return JSONResponse({"error": exc.message, "code": exc.key, **exc.extra}, status_code=exc.status)

    # ----- System -------------------------------------------------------------
    @app.get("/api/system")
    def system():
        return {
            "version": __version__,
            "build": fingerprint,
            "ffmpeg": cfg.ffmpeg,
            "ffprobe": cfg.ffprobe,
            "database": str(cfg.database),
            "log_file": str(cfg.log_file) if cfg.log_file else None,
        }

    @app.post("/api/shutdown")
    def shutdown(request: Request):
        """Server beenden (Knopf in den Einstellungen; wichtig ohne Terminal, z. B. AppImage)."""
        stop = getattr(request.app.state, "request_shutdown", None)
        if stop is None:
            raise AppError(501, "errors.shutdown_unavailable")
        streams.stop_all()
        threading.Timer(0.3, stop).start()
        return {"ok": True}

    @app.get("/api/stats")
    def get_stats(conn=Conn):
        return library.stats(conn)

    # ----- Einstellungen --------------------------------------------------------
    @app.get("/api/settings")
    def get_settings(conn=Conn):
        result = {k: db.get_setting(conn, k) for k in db.DEFAULT_SETTINGS}
        result["dashboard_filter"] = _dashboard_filter(conn)
        result["delete_permanently"] = app.state.delete_permanently
        return result

    def _dashboard_filter(conn) -> dict:
        """Gespeicherter Schnellfilter; Schlüssel einer früheren Fassung werden ignoriert."""
        default = db.DEFAULT_SETTINGS["dashboard_filter"]
        stored = db.get_setting(conn, "dashboard_filter") or {}
        return {k: bool(stored.get(k, v)) for k, v in default.items()}

    @app.put("/api/settings")
    def put_settings(body: SettingsIn, conn=Conn):
        if body.extensions is not None:
            exts = []
            for e in body.extensions:
                e = e.strip().lower()
                if not e:
                    continue
                if not e.startswith("."):
                    e = "." + e
                if len(e) < 2 or any(c in e for c in "/\\ *?"):
                    raise AppError(400, "errors.extension_invalid", {"extension": e})
                if e not in exts:
                    exts.append(e)
            if not exts:
                raise AppError(400, "errors.extension_required")
            db.set_setting(conn, "extensions", exts)
        if body.scan_on_start is not None:
            db.set_setting(conn, "scan_on_start", body.scan_on_start)
        if body.cut_backup is not None:
            db.set_setting(conn, "cut_backup", body.cut_backup)
        if body.cut_trash is not None:
            db.set_setting(conn, "cut_trash", body.cut_trash)
        if body.theme is not None:
            if body.theme not in ("auto", "light", "dark"):
                raise AppError(400, "errors.theme_unknown", {"theme": body.theme})
            db.set_setting(conn, "theme", body.theme)
        if body.language is not None:
            if body.language != i18n.AUTO and body.language not in i18n.catalogs():
                raise AppError(400, "errors.language_unknown", {"language": body.language})
            db.set_setting(conn, "language", body.language)
        if body.dashboard_filter is not None:
            current = _dashboard_filter(conn)
            current.update(body.dashboard_filter.model_dump(exclude_none=True))
            db.set_setting(conn, "dashboard_filter", current)
        conn.commit()
        if body.language is not None:
            app.state.language = body.language
        if body.delete_permanently is not None:
            app.state.delete_permanently = body.delete_permanently
            log.info("Löschen im Player: %s", "endgültig" if body.delete_permanently else "in den Papierkorb")
        return get_settings(conn)

    # ----- Ordner -------------------------------------------------------------
    @app.get("/api/folders")
    def get_folders(conn=Conn):
        return folders.list_folders(conn)

    @app.post("/api/folders", status_code=201)
    def post_folder(body: FolderIn, conn=Conn):
        return folders.add_folder(conn, body.path)

    @app.patch("/api/folders/{folder_id}")
    def patch_folder(folder_id: int, body: FolderPatch, conn=Conn):
        if scanner.running:
            raise AppError(409, "errors.scan_folder_change")
        result: dict = {"id": folder_id}
        if body.path is not None:
            result.update(folders.relocate_folder(conn, folder_id, body.path))
        if body.enabled is not None:
            folders.set_enabled(conn, folder_id, body.enabled)
            result["enabled"] = body.enabled
        return result

    @app.delete("/api/folders/{folder_id}")
    def delete_folder(folder_id: int, body: FolderDelete, conn=Conn):
        if scanner.running:
            raise AppError(409, "errors.scan_folder_delete")
        return folders.delete_folder(conn, folder_id, body.delete_videos)

    # ----- Scan -----------------------------------------------------------------
    @app.get("/api/scan")
    def scan_status():
        return {"running": scanner.running, **scanner.progress.to_dict()}

    @app.post("/api/scan", status_code=202)
    def scan_start(_body: Empty | None = None):
        if not scanner.start():
            raise AppError(409, "errors.scan_running")
        return scan_status()

    @app.post("/api/scan/cancel")
    def scan_cancel(_body: Empty | None = None):
        return {"cancelled": scanner.cancel()}

    # ----- Fehlende Videos und Zuordnung -----------------------------------------
    @app.get("/api/missing")
    def get_missing(page: int = 1, conn=Conn):
        return folders.list_missing(conn, page, db.get_setting(conn, "page_size"))

    @app.delete("/api/missing/{video_id}")
    def delete_missing(video_id: int, conn=Conn):
        return {"removed": folders.remove_missing(conn, video_id)}

    @app.delete("/api/missing")
    def delete_all_missing(conn=Conn):
        return {"removed": folders.remove_missing(conn)}

    @app.get("/api/review")
    def get_review(conn=Conn):
        return folders.list_review(conn)

    @app.post("/api/review")
    def post_review(body: ReviewIn, conn=Conn):
        return folders.resolve_review(conn, body.video_id, body.missing_id)

    # ----- Videos -----------------------------------------------------------------
    @app.get("/api/videos/untagged")
    def get_untagged(
        sort: str = "path", dir: str = "asc", page: int = Query(1, ge=1), conn=Conn
    ):
        return library.untagged(conn, sort, dir, page, db.get_setting(conn, "page_size"))

    @app.get("/api/videos/dashboard")
    def get_dashboard_videos(
        tagged: bool = False, rated: bool = False,
        sort: str = "path", dir: str = "asc", page: int = Query(1, ge=1), conn=Conn
    ):
        return library.filtered(conn, tagged, rated, sort, dir, page, db.get_setting(conn, "page_size"))

    @app.get("/api/videos/dashboard/next")
    def get_next_filtered(after: int | None = None, sort: str = "path", dir: str = "asc", conn=Conn):
        """Nächstes Video im gespeicherten Schnellfilter des Dashboards."""
        f = _dashboard_filter(conn)
        return {"id": library.next_filtered(conn, after, f["tagged"], f["rated"], sort, dir)}

    @app.get("/api/videos/untagged/next")
    def get_next_untagged(after: int | None = None, sort: str = "path", dir: str = "asc", conn=Conn):
        return {"id": library.next_untagged(conn, after, sort, dir)}

    @app.post("/api/videos/tags")
    def post_bulk_tags(body: BulkTagsIn, conn=Conn):
        return tagging.bulk_tags(conn, body.video_ids, body.add, body.remove)

    @app.get("/api/videos/{video_id}/neighbors")
    def get_neighbors(video_id: int, sort: str = "path", dir: str = "asc", conn=Conn):
        return library.neighbors(conn, video_id, sort, dir)

    @app.get("/api/videos/{video_id}")
    def get_video(video_id: int, conn=Conn):
        return library.video_detail(conn, video_id)

    @app.put("/api/videos/{video_id}/tags")
    def put_video_tags(video_id: int, body: VideoTagsIn, conn=Conn):
        return tagging.set_video_tags(conn, video_id, body.tag_ids)

    @app.put("/api/videos/{video_id}/rating")
    def put_rating(video_id: int, body: RatingIn, conn=Conn):
        return library.set_rating(conn, video_id, body.rating)

    @app.delete("/api/videos/{video_id}")
    def delete_video(video_id: int, body: VideoDelete, conn=Conn):
        # Laufende Wiedergabe dieses Tabs beenden, damit die Datei nicht mehr geöffnet ist
        streams.stop_tab(body.tab[:64])
        return library.delete_video(conn, video_id, keep_file=body.keep_file,
                                    permanent=body.permanent and app.state.delete_permanently)

    cut_lock = threading.Lock()

    @app.post("/api/videos/{video_id}/cut")
    def cut_video(video_id: int, body: CutIn, conn=Conn):
        if scanner.running:
            raise AppError(409, "errors.scan_cut")
        if not cut_lock.acquire(blocking=False):
            raise AppError(409, "cut_errors.busy")
        try:
            # Wiedergabe dieses Tabs beenden, damit die Datei nicht mehr geöffnet ist (Windows)
            streams.stop_tab(body.tab[:64])
            backup = body.backup if body.backup is not None else bool(db.get_setting(conn, "cut_backup"))
            to_trash = body.trash if body.trash is not None else bool(db.get_setting(conn, "cut_trash"))
            result = cutting.cut_video(conn, cfg.ffmpeg, cfg.ffprobe, video_id, body.remove, backup, to_trash)
        finally:
            cut_lock.release()
        result["video"] = library.video_detail(conn, video_id)
        return result

    @app.get("/api/videos/{video_id}/stream")
    def stream(video_id: int, t: float = Query(0, ge=0), tab: str = "default", conn=Conn):
        row = conn.execute(
            "SELECT path, status, container, video_codec, audio_codec FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        if row is None:
            raise AppError(404, "errors.video_not_found")
        path = row["path"]
        if row["status"] == "missing" or not os.path.isfile(long_path(path)):
            raise AppError(404, "errors.video_unavailable")
        mode = delivery_mode(row["container"], row["video_codec"], row["audio_codec"])
        if mode == DIRECT:
            streams.stop_tab(tab)
            media = "video/webm" if row["container"] == "webm" else "video/mp4"
            return FileResponse(long_path(path), media_type=media)
        if not cfg.ffmpeg:
            raise AppError(503, "errors.ffmpeg_missing")
        args = ffmpeg_stream_args(cfg.ffmpeg, path, t, row["video_codec"], row["audio_codec"])
        proc = streams.start(tab[:64], args)
        return StreamingResponse(
            streams.iterate(tab[:64], proc),
            media_type="video/mp4",
            headers={"Cache-Control": "no-store", "X-Delivery": mode},
        )

    @app.post("/api/streams/stop")
    def stop_stream(body: StreamStop):
        return {"stopped": streams.stop_tab(body.tab[:64])}

    # ----- Tags -----------------------------------------------------------------
    @app.get("/api/tags")
    def get_tags(conn=Conn):
        return tagging.list_tags(conn)

    @app.post("/api/tags", status_code=201)
    def post_tag(body: TagIn, conn=Conn):
        return tagging.create_tag(conn, body.name, body.description)

    @app.patch("/api/tags/{tag_id}")
    def patch_tag(tag_id: int, body: TagPatch, conn=Conn):
        return tagging.update_tag(conn, tag_id, body.name, body.description, body.merge)

    @app.delete("/api/tags/{tag_id}")
    def delete_tag(tag_id: int, conn=Conn):
        return tagging.delete_tag(conn, tag_id)

    # ----- Suche ----------------------------------------------------------------
    @app.get("/api/search")
    def get_search(
        q: str = "",
        name: str = "",
        status: str = "all",
        folder: int | None = None,
        missing: bool = False,
        min_rating: int | None = None,
        rating: str = "",
        sort: str = "path",
        dir: str = "asc",
        page: int = Query(1, ge=1),
        conn=Conn,
    ):
        params = searching.SearchParams(q=q, name=name, status=status, folder=folder, missing=missing,
                                        min_rating=min_rating, rating=rating, sort=sort, dir=dir)
        return searching.search(conn, params, page, db.get_setting(conn, "page_size"))

    @app.get("/api/search/check")
    def get_search_check(q: str = "", conn=Conn):
        return searching.check(conn, q)

    # ----- Export ---------------------------------------------------------------
    def _file(body: bytes, count: int, fmt: str, q: str = "") -> Response:
        media = {"m3u": "audio/x-mpegurl", "csv": "text/csv"}[fmt]
        return Response(body, media_type=f"{media}; charset=utf-8", headers={
            "Content-Disposition": playlist.content_disposition(playlist.export_filename(fmt, q)),
            "X-Export-Count": str(count),
        })

    def _download(rows: list[dict], fmt: str, q: str = "") -> Response:
        if fmt not in ("m3u", "csv"):
            raise AppError(400, "errors.export_format_unknown", {"format": fmt})
        return _file(playlist.to_m3u(rows) if fmt == "m3u" else playlist.to_csv(rows), len(rows), fmt, q)

    @app.get("/api/export/search.{fmt}")
    def export_search(
        fmt: str,
        q: str = "",
        name: str = "",
        status: str = "all",
        folder: int | None = None,
        min_rating: int | None = None,
        rating: str = "",
        sort: str = "path",
        dir: str = "asc",
        conn=Conn,
    ):
        params = searching.SearchParams(q=q, name=name, status=status, folder=folder,
                                        min_rating=min_rating, rating=rating, sort=sort, dir=dir)
        return _download(playlist.rows_for_search(conn, params), fmt, q)

    @app.post("/api/export/sql")
    def export_sql(body: SqlExportIn, conn=Conn):
        ids, columns, rows = sqlconsole.export_query(cfg.database, body.query)
        if not ids and body.format == "csv":  # z. B. Videos je Tag: die Tabelle selbst
            return _file(playlist.table_to_csv(columns, rows), len(rows), "csv")
        if not ids and body.format == "m3u":
            raise AppError(400, "sql_errors.no_videos")
        return _download(playlist.rows_for_ids(conn, ids), body.format)

    # ----- CSV-Import -----------------------------------------------------------
    @app.post("/api/import/csv/preview")
    def preview_csv_import(body: CsvImportIn, conn=Conn):
        return csvimport.preview(conn, csvimport.decode_upload(body.content), body.mode, body.folders)

    @app.post("/api/import/csv")
    def post_csv_import(body: CsvImportIn, conn=Conn):
        if scanner.running:
            raise AppError(409, "errors.scan_csv_import")
        result = csvimport.apply(conn, csvimport.decode_upload(body.content), body.mode, body.folders)
        log.info("CSV-Import: %d geändert, %d neu, %d Zeilen übersprungen",
                 result["changed"], result["created"], result["problem_count"])
        return result

    # ----- SQL-Konsole ------------------------------------------------------------
    @app.get("/api/sql/schema")
    def get_sql_schema(conn=Conn):
        return sqlconsole.schema(conn)

    @app.post("/api/sql")
    def post_sql(body: SqlIn):
        # Direkt als JSON: Der Umweg über FastAPIs Umwandlung dauert bei großen Ergebnissen zu lange
        return JSONResponse(sqlconsole.run_query(cfg.database, body.query))

    @app.get("/api/sql/saved")
    def get_saved_queries(conn=Conn):
        return sqlconsole.list_saved(conn)

    @app.post("/api/sql/saved")
    def post_saved_query(body: SqlSaveIn, conn=Conn):
        return sqlconsole.save_query(conn, cfg.database, body.name, body.query, body.overwrite)

    @app.delete("/api/sql/saved/{query_id}")
    def delete_saved_query(query_id: int, conn=Conn):
        return sqlconsole.delete_saved(conn, query_id)

    # ----- Frontend -------------------------------------------------------------
    @app.get("/api/i18n.js")
    def get_i18n_script():
        """Texte der gewählten Sprache; jede Seite lädt sie im <head>."""
        return Response(i18n.browser_script(), media_type="text/javascript; charset=utf-8",
                        headers={"Cache-Control": "no-store"})

    app.mount("/", FrontendFiles(directory=STATIC_DIR, html=True), name="static")
    return app
