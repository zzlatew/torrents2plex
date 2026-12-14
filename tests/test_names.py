import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DEST_DIR", "/media")
import media_copier as mc  # noqa: E402


class ShowNameTest(unittest.TestCase):
    def test_show_names(self):
        self.assertEqual(mc.parse_show("Nocturne.S01E07.2160p.ATVP.WEB-DL.DV.HDR10+.DDP5.1.Atmos.H265.MP4-BTM"), "Nocturne")
        self.assertEqual(mc.parse_show("The.Night.Manager.S02E01.HLG.2160p.WEB.h265-ETHEL"), "The Night Manager")
        self.assertEqual(mc.parse_show("Severance.S02.COMPLETE.2160p"), "Severance")

    def test_episode(self):
        self.assertEqual(mc.parse_episode("Nocturne.S01E07.2160p.mkv"), (1, "S01E07"))

    def test_target_tv(self):
        name = "Nocturne.S01E07.2160p.ATVP.WEB-DL.DV.HDR10+.DDP5.1.Atmos.H265.MP4-BTM"
        dst = mc.target_for("tv", name, "/source/tv/%s/%s.mkv" % (name, name), name + ".mkv")
        self.assertEqual(dst, "/media/TV/Nocturne/Season 01/Nocturne S01E07.mkv")

    def test_season_pack(self):
        item = "Severance.S02.COMPLETE.2160p"
        f = "Severance.S02E03.2160p.WEB.mkv"
        dst = mc.target_for("tv", item, "/source/tv/%s/%s" % (item, f), f)
        self.assertEqual(dst, "/media/TV/Severance/Season 02/Severance S02E03.mkv")

    def test_movie(self):
        item = "Dune.Part.Two.2024.2160p.WEB-DL.mkv"
        dst = mc.target_for("movies", item, "/source/movies/" + item, item)
        self.assertEqual(dst, "/media/Movies/Dune Part Two (2024)/Dune Part Two (2024).mkv")


if __name__ == "__main__":
    unittest.main()
