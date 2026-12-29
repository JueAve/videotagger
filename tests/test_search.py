"""Abnahme Phase 2: alle Beispiele aus 7.1 liefern das erwartete Ergebnis."""
from contextlib import closing

import pytest

from videotagger import database as db
from videotagger import search as s
from videotagger.app import create_app
from videotagger.errors import AppError


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    c = db.connect(path)
    c.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, '/v', 1, 'x'), (2, '/w', 0, 'x')")
    # Videos und ihre Tags
    videos = {
        1: ("nur_a.mkv", ["A"]),
        2: ("a_b.mkv", ["A", "B"]),
        3: ("a_c.mkv", ["A", "C"]),
        4: ("a_b_c.mkv", ["A", "B", "C"]),
        5: ("nur_b.mkv", ["B"]),
        6: ("b_c.mkv", ["B", "C"]),
        7: ("ohne.mkv", []),
        8: ("Road Trip Übersee.mp4", ["Road Trip"]),
    }
    tag_ids = {}
    for name in ["A", "B", "C", "Road Trip"]:
        cur = c.execute("INSERT INTO tags(name, created_at) VALUES (?, 'x')", (name,))
        tag_ids[name] = cur.lastrowid
    for vid, (fn, tags) in videos.items():
        c.execute(
            "INSERT INTO videos(id, folder_id, path, filename, size_bytes, status, imported_at) "
            "VALUES (?, 1, ?, ?, 1, 'ok', 'x')", (vid, f"/v/{fn}", fn))
        for t in tags:
            c.execute("INSERT INTO video_tags VALUES (?, ?, 'x')", (vid, tag_ids[t]))
    # fehlendes Video mit A und B, Video in deaktiviertem Ordner mit A
    c.execute("INSERT INTO videos(id, folder_id, path, filename, size_bytes, status, imported_at) "
              "VALUES (9, 1, '/v/weg.mkv', 'weg.mkv', 1, 'missing', 'x'), "
              "(10, 2, '/w/aus.mkv', 'aus.mkv', 1, 'ok', 'x')")
    c.executemany("INSERT INTO video_tags VALUES (?, ?, 'x')",
                  [(9, tag_ids["A"]), (9, tag_ids["B"]), (10, tag_ids["A"])])
    c.commit()
    yield c
    c.close()


def ids(conn, q, **kw):
    r = s.search(conn, s.SearchParams(q=q, **kw), page_size=100)
    return {i["id"] for i in r["items"]}


# Beispiele aus 7.1
@pytest.mark.parametrize("query, expected", [
    ("A UND B", {2, 4}),
    ("A ODER B", {1, 2, 3, 4, 5, 6}),
    ("A UND B UND NICHT C", {2}),
    ("A UND (B ODER C)", {2, 3, 4}),
])
def test_spec_examples(conn, query, expected):
    assert ids(conn, query) == expected


@pytest.mark.parametrize("query, expected", [
    ("a and b", {2, 4}),                          # englische Operatoren, Kleinschreibung
    ("A OR B AND C", {1, 2, 3, 4, 6}),            # UND vor ODER
    ("(A OR B) AND C", {3, 4, 6}),
    ("NICHT A", {5, 6, 7, 8}),                    # NICHT vor UND
    ("NICHT A UND B", {5, 6}),
    ("NICHT (A ODER B)", {7, 8}),
    ("NICHT NICHT C", {3, 4, 6}),
    ('"Road Trip"', {8}),
    ('"road trip" ODER c', {3, 4, 6, 8}),        # Tag-Namen ohne Groß-/Kleinschreibung
    ("((A UND (B)) ODER (C UND NICHT (A)))", {2, 4, 6}),
    ("", {1, 2, 3, 4, 5, 6, 7, 8}),
])
def test_precedence_and_nesting(conn, query, expected):
    assert ids(conn, query) == expected


def test_unknown_tag_matches_nothing(conn):
    r = s.search(conn, s.SearchParams(q="A UND Unbekannt"))
    assert r["items"] == [] and r["unknown_tags"] == [{"name": "Unbekannt", "start": 6, "end": 15}]
    assert ids(conn, "NICHT Unbekannt") == {1, 2, 3, 4, 5, 6, 7, 8}


@pytest.mark.parametrize("query, start, end", [
    ("A UND", 2, 5),
    ("A UND (B", 6, 8),
    ("A )", 2, 3),
    ('"Road Trip', 0, 10),
    ("Road Trip", 0, 9),           # fehlender Operator
    ("UND A", 0, 3),
    ("()", 0, 2),
    ("A ODER ODER B", 7, 11),
])
def test_syntax_errors_have_position(conn, query, start, end):
    with pytest.raises(s.SearchSyntaxError) as e:
        s.parse(query)
    assert (e.value.start, e.value.end) == (start, end), e.value.message


def test_injection_is_just_a_tag_name(conn):
    assert ids(conn, "x';DROP_TABLE_videos;--") == set()
    assert conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0] == 10


def test_deep_nesting_limited(conn):
    with pytest.raises(s.SearchSyntaxError):
        s.parse("(" * 200 + "A" + ")" * 200)


def test_filters(conn):
    assert ids(conn, "", name="ÜBERSEE") == {8}               # Teilsuche mit Umlauten
    assert ids(conn, "", name="a_") == {2, 3, 4}
    assert ids(conn, "", status="untagged") == {7}
    assert ids(conn, "B", status="tagged") == {2, 4, 5, 6}
    assert ids(conn, "A UND B", missing=True) == {2, 4, 9}    # auch fehlende anzeigen
    assert ids(conn, "A", folder=2) == set()                   # deaktivierter Ordner bleibt ausgeblendet
    assert ids(conn, "A", folder=1) == {1, 2, 3, 4}


def test_sort_and_paging(conn):
    p = s.SearchParams(q="A ODER B", sort="name", dir="desc")
    r = s.search(conn, p, page=1, page_size=4)
    assert r["total"] == 6 and len(r["items"]) == 4
    names = [i["filename"] for i in r["items"]]
    assert names == sorted(names, key=str.lower, reverse=True)
    assert len(s.search(conn, p, page=2, page_size=4)["items"]) == 2
    assert r["items"][0]["tags"] == ["B"]  # nur_b.mkv


def test_api(tmp_path):
    from fastapi.testclient import TestClient
    from videotagger.config import Config
    cfg = Config(database=tmp_path / "v.db", log_file=None)
    with TestClient(create_app(cfg), base_url="http://127.0.0.1:8000",
                    headers={"Origin": "http://127.0.0.1:8000"}) as c:
        c.post("/api/tags", json={"name": "Urlaub"})
        assert c.get("/api/search", params={"q": "Urlaub UND"}).json()["position"] == {"start": 7, "end": 10}
        assert c.get("/api/search", params={"q": "urlaub"}).json()["total"] == 0
        chk = c.get("/api/search/check", params={"q": "Urlaub ODER Sommer"}).json()
        assert chk["ok"] and chk["unknown_tags"][0]["name"] == "Sommer"
        assert c.get("/api/search/check", params={"q": "("}).json()["ok"] is False


@pytest.fixture
def rated(conn):
    # Bewertungen: 1→5, 2→3, 3→3, 4→1, 5→4; übrige unbewertet
    conn.executemany("UPDATE videos SET rating = ? WHERE id = ?", [(5, 1), (3, 2), (3, 3), (1, 4), (4, 5)])
    conn.commit()
    return conn


@pytest.mark.parametrize("query, expected", [
    ("A UND bewertung:3", {2, 3}),                 # Beispiel: Tag A und genau 3 Sterne
    ("bewertung:3", {2, 3}),
    ("Bewertung:3-5 UND B", {2, 5}),
    ("bewertung:>=4", {1, 5}),
    ("bewertung:4+", {1, 5}),
    ("bewertung:<3", {4}),
    ("bewertung:keine", {6, 7, 8}),
    ("A UND NICHT bewertung:keine UND NICHT bewertung:5", {2, 3, 4}),
    ("(bewertung:5 ODER bewertung:1) UND C", {4}),
    ("rating:3", {2, 3}),
])
def test_rating_in_query(rated, query, expected):
    assert ids(rated, query) == expected


@pytest.mark.parametrize("bad", ["bewertung:6", "bewertung:", "bewertung:5-3", "bewertung:abc", "bewertung:<1"])
def test_invalid_rating_is_syntax_error(rated, bad):
    with pytest.raises(s.SearchSyntaxError) as e:
        s.parse(f"A UND {bad}")
    assert (e.value.start, e.value.end) == (6, 6 + len(bad))


def test_quoted_rating_is_tag_name(rated):
    r = s.search(rated, s.SearchParams(q='"bewertung:3"'))
    assert r["items"] == [] and r["unknown_tags"][0]["name"] == "bewertung:3"


def test_rating_filter_param(rated):
    assert ids(rated, "A", rating="3") == {2, 3}
    assert ids(rated, "", rating=">=4") == {1, 5}
    assert ids(rated, "", rating="keine") == {6, 7, 8}
    with pytest.raises(AppError):
        ids(rated, "", rating="7")


def test_page_size_5000(cfg, client):
    """Die Suche zeigt 5000 Treffer pro Seite, auch wenn page_size mit einem anderen Wert gespeichert ist."""
    with closing(db.connect(cfg.database)) as c:
        db.set_setting(c, "page_size", 50)
        c.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, '/v', 1, 'x')")
        c.executemany("INSERT INTO videos(id, folder_id, path, filename, size_bytes, status, imported_at) "
                      "VALUES (?, 1, ?, ?, 1, 'ok', 'x')",
                      [(i, f"/v/{i:05}.mkv", f"{i:05}.mkv") for i in range(1, 5004)])
        c.execute("INSERT INTO tags(id, name, created_at) VALUES (1, 'A', 'x')")
        c.executemany("INSERT INTO video_tags VALUES (?, 1, 'x')", [(i,) for i in range(1, 5004)])
        c.commit()
    first = client.get("/api/search", params={"q": "A"}).json()
    assert (first["total"], first["page_size"], len(first["items"])) == (5003, 5000, 5000)
    assert first["items"][-1]["tags"] == ["A"]
    second = client.get("/api/search", params={"q": "A", "page": 2}).json()
    assert [i["id"] for i in second["items"]] == [5001, 5002, 5003]
    # Das Dashboard blättert weiter in kleinen Seiten
    assert len(client.get("/api/videos/dashboard", params={"tagged": True}).json()["items"]) == 50
