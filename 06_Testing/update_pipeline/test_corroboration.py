import sys, pathlib, unittest, datetime as dt
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/"10_Operations/scripts"))
import coe_corroboration as c
LABEL="DECEMBER 2026 2nd Open Bidding Exercise"
HTML=f"<p>{LABEL} has ended on 23/12/2026 16:00:00 hrs</p><h2>Results for {LABEL}</h2><table><tr><th colspan='2'>Category</th><th>Quota</th><th>QP($)</th></tr><tr><td>A</td><td>Car</td><td>1252</td><td>115001</td></tr><tr><td>B</td><td>Car</td><td>951</td><td>90001</td></tr></table>"
DATA={"exercise":{"month":"2026-12","bidding_no":2},"premiums_sgd":{"A":115001,"B":90001}}
NOW=dt.datetime(2026,12,25,tzinfo=c.SGT)
class Tests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(c.verify(HTML,DATA,NOW),"2026-12-23T16:00:00+08:00")
    def test_rejections(self):
        for html in [HTML.replace("115001","115002"),HTML.replace("90001",""),HTML.replace("QP($)","PQP($)"),HTML.replace("23/12/2026","26/12/2026"),HTML.replace("has ended","will end"),HTML+HTML,HTML.replace("<td>B</td>","<td>A</td>"),HTML.replace("2nd","1st")]:
            with self.subTest(html=html), self.assertRaises(ValueError):
                c.verify(html,DATA,NOW)
    def test_old_bid_rejected_when_newer_same_month_result_completed(self):
        old = {"exercise":{"month":"2026-12","bidding_no":1},"premiums_sgd":{"A":128790,"B":128989}}
        with self.assertRaisesRegex(ValueError, "exercise timing mismatch"):
            c.verify(HTML, old, NOW)

if __name__=="__main__": unittest.main()
