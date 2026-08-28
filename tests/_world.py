"""合成测试世界：程序化生成 in/dl.zip 与 in/songs.zip（全部数据为合成，零真实素材）。"""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

# 极小的合法 PNG（1x1 透明像素），仅用于占位封面
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6260000000060005"
    "27de41ba0000000049454e44ae426082"
)


@dataclass
class SongSpec:
    """一首合成歌曲的元数据与文件需求。"""

    sid: str
    set_: str | None = "testpack"
    bpm_base: float | None = 160
    bpm_raw: object = None
    ratings: dict[int, float] = field(default_factory=lambda: {0: 3.0, 1: 6.5, 2: 9.6})
    artist: object = "Test Artist"
    title_localized: dict | None = None
    search_title: dict | None = None
    paid: bool = True  # True -> 进 dl.zip + songs/dl_<sid>/；False -> 免费歌进 songs/<sid>/
    video: bool = False  # 是否附带 .mp4
    jacket: str = "1080_base.jpg"  # "base.jpg" / "1080_base.jpg" / "" (无封面)
    difficulties: tuple[int, ...] = (0, 1, 2)  # 谱面难度序号

    def songlist_entry(self) -> dict[str, object]:
        return {
            "id": self.sid,
            "set": self.set_,
            "bpm_base": self.bpm_base,
            "bpm": self.bpm_raw,
            "difficulties": [
                {"ratingClass": rc, "rating": rating} for rc, rating in sorted(self.ratings.items())
            ],
            "artist": self.artist,
            "title_localized": self.title_localized,
            "search_title": self.search_title,
        }


@dataclass
class WorldSpec:
    songs: list[SongSpec]
    packs: list[dict[str, object]] = field(default_factory=list)
    # 额外塞进 songs/ 的干扰目录（如 tutorial/random/pack）
    noise_dirs: tuple[str, ...] = ("tutorial", "random", "pack")
    with_packlist_cover: bool = True


def _zip_write(zf: zipfile.ZipFile, name: str, content: bytes) -> None:
    zf.writestr(name, content)


def make_world(root: Path, spec: WorldSpec) -> tuple[Path, Path]:
    """在 root 下生成 in/dl.zip 与 in/songs.zip，返回两个 zip 的路径。"""
    in_dir = root / "in"
    in_dir.mkdir(parents=True, exist_ok=True)

    dl_zip_path = in_dir / "dl.zip"
    songs_zip_path = in_dir / "songs.zip"

    songlist_entries: list[dict[str, object]] = []
    packlist_items: list[dict[str, object]] = []
    pack_covers: dict[str, None] = {}

    for pack in spec.packs:
        packlist_items.append(pack)
        pack_covers[str(pack["id"])] = None

    with zipfile.ZipFile(dl_zip_path, "w") as dl_zip:
        for song in spec.songs:
            if not song.paid:
                continue
            for idx in song.difficulties:
                _zip_write(dl_zip, f"dl/{song.sid}_{idx}", f"aff-{song.sid}-{idx}".encode())
                _zip_write(dl_zip, f"dl/{song.sid}_audio_{idx}", f"ogg-{song.sid}-{idx}".encode())
            _zip_write(dl_zip, f"dl/{song.sid}", f"ogg-base-{song.sid}".encode())

    with zipfile.ZipFile(songs_zip_path, "w") as songs_zip:
        for song in spec.songs:
            folder = f"songs/dl_{song.sid}" if song.paid else f"songs/{song.sid}"
            if not song.paid:
                for idx in song.difficulties:
                    _zip_write(songs_zip, f"{folder}/{idx}.aff", f"aff-{song.sid}-{idx}".encode())
            if song.video:
                _zip_write(songs_zip, f"{folder}/{song.sid}.mp4", b"fake-video")
            if song.jacket:
                _zip_write(songs_zip, f"{folder}/{song.jacket}", TINY_PNG)
            if song.paid:
                # 付费歌的音频由 base.ogg 提供（dl 包内无扩展名文件）
                pass
            else:
                _zip_write(songs_zip, f"{folder}/base.ogg", f"ogg-base-{song.sid}".encode())
            songlist_entries.append(song.songlist_entry())
        for noise in spec.noise_dirs:
            _zip_write(songs_zip, f"songs/{noise}/placeholder.txt", b"noise")
        for set_id in pack_covers:
            if spec.with_packlist_cover:
                _zip_write(songs_zip, f"songs/pack/1080_select_{set_id}.png", TINY_PNG)
        _zip_write(
            songs_zip,
            "songs/songlist",
            json.dumps({"songs": songlist_entries}, ensure_ascii=False).encode(),
        )
        _zip_write(
            songs_zip,
            "songs/packlist",
            json.dumps(packlist_items, ensure_ascii=False).encode(),
        )
    _zip_write_placeholder_fallback(in_dir)

    return dl_zip_path, songs_zip_path


def _zip_write_placeholder_fallback(in_dir: Path) -> None:
    (in_dir / "pack.png").write_bytes(TINY_PNG)
