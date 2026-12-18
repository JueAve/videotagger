from videotagger.video import DIRECT, REMUX, TRANSCODE, delivery_mode, ffmpeg_stream_args, fingerprint


def test_delivery_modes():
    assert delivery_mode("mp4", "h264", "aac") == DIRECT
    assert delivery_mode("webm", "vp9", "opus") == DIRECT
    assert delivery_mode("matroska", "h264", "aac") == REMUX
    assert delivery_mode("mov", "h264", "aac") == REMUX
    assert delivery_mode("matroska", "hevc", "ac3") == TRANSCODE
    assert delivery_mode("matroska", "h264", "dts") == TRANSCODE
    assert delivery_mode("mp4", "hevc", "aac") == TRANSCODE
    assert delivery_mode("avi", "mpeg4", "mp3") == TRANSCODE


def test_only_affected_stream_is_reencoded():
    args = ffmpeg_stream_args("ffmpeg", "/v/a.mkv", 12.5, "h264", "ac3")
    assert args[args.index("-c:v") + 1] == "copy"
    assert args[args.index("-c:a") + 1] == "aac"
    assert args[args.index("-ss") + 1] == "12.500"
    args = ffmpeg_stream_args("ffmpeg", "/v/a.mkv", 0, "hevc", "aac")
    assert args[args.index("-c:v") + 1] == "libx264" and "veryfast" in args
    assert args[args.index("-c:a") + 1] == "copy"
    assert "-ss" not in args


def test_fingerprint_head_and_tail(tmp_path):
    big = tmp_path / "big.bin"
    data = bytearray(10 * 1024 * 1024)
    big.write_bytes(data)
    fp1 = fingerprint(str(big), len(data))
    data[5 * 1024 * 1024] = 1  # Mitte: nicht im Fingerabdruck
    big.write_bytes(data)
    assert fingerprint(str(big), len(data)) == fp1
    data[-1] = 1  # Ende: im Fingerabdruck
    big.write_bytes(data)
    assert fingerprint(str(big), len(data)) != fp1
    assert fp1.startswith(f"{len(data)}:")
