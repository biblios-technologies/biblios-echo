"""Local regressions; no network or external services."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import echo


class EchoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.context = contextlib.ExitStack()
        self.addCleanup(self.context.close)
        self.path = Path(self.tmp.name)
        self.context.enter_context(patch.multiple(echo, DB=self.path / 'test.db', DEMO=True, MODE='offline'))
        echo.init()

    def test_finds_distinct_timestamped_sermon_for_topic(self):
        top = echo.search('what to do when I feel anxious')[0]
        self.assertEqual(top['title'], 'Peace in the Middle of It')
        self.assertEqual(top['start_time_seconds'], 74)
        self.assertEqual(len({r['id'] for r in echo.search('anxiety')}), len(echo.search('anxiety')))

    def test_scripture_query_and_no_match(self):
        self.assertEqual(echo.search('Romans 5 perseverance')[0]['title'], 'Hope That Holds')
        self.assertEqual(echo.search('lithium telescope astronomy'), [])
        self.assertEqual(echo.search('Romans 8'), [])

    def test_title_search(self):
        self.assertEqual(echo.search('A Table With Room')[0]['title'], 'A Table With Room')

    def test_ignores_samples_when_demo_disabled(self):
        with patch.object(echo,'DEMO',False):
            self.assertEqual(echo.search('perseverance'), [])

    def test_chunks_split_timestamp_gaps(self):
        rows = list(echo.chunks([(0.25,1.1,'One'),(3,5,'Two'),(60.45,63,'Three')]))
        self.assertEqual(rows,[(0.25,'One Two'),(60.45,'Three')])

    def test_youtube_validation_never_accepts_arbitrary_host(self):
        self.assertEqual(echo.youtube_url('https://youtu.be/ABCDEFGHIJK?x=1'),
                         'https://www.youtube.com/watch?v=ABCDEFGHIJK')
        for url in ('https://youtube.com.evil.test/watch?v=ABCDEFGHIJK',
                    'https://user@youtube.com/watch?v=ABCDEFGHIJK',
                    'https://youtube.com/playlist?list=UUsample',
                    'http://youtube.com/watch?v=ABCDEFGHIJK'):
            with self.assertRaises(ValueError):
                echo.youtube_url(url)

    def test_feed_waits_for_original_and_deduplicates(self):
        response = {'items':[{'snippet':{'title':'A new sermon'},
                             'contentDetails':{'videoId':'ABCDEFGHIJK'}}]}
        read = lambda *a,**kw: io.BytesIO(json.dumps(response).encode())
        with patch.multiple(echo, KEY='sample', PLAYLIST='sample', INBOX=str(self.path)), patch.object(echo.POOL, 'submit') as submit:
            echo.poll(read)
            echo.poll(read)
            self.assertEqual(submit.call_count,0)
            with echo.db() as c:
                rows = c.execute("SELECT status FROM jobs WHERE id='yt-ABCDEFGHIJK'").fetchall()
            self.assertEqual([r[0] for r in rows],['discovering'])
            (self.path / 'ABCDEFGHIJK.wav').touch()
            echo.poll(read)
            echo.poll(read)
            self.assertEqual(submit.call_count,1)


if __name__ == '__main__':
    unittest.main()
