"""Fail closed unless LTA completed results agree with the dataset."""
import datetime as dt
import re
from html import unescape
import urllib.request

URL = "https://onemotoring.lta.gov.sg/content/onemotoring/home/buying/coe-open-bidding.html"
SGT = dt.timezone(dt.timedelta(hours=8))

def verify(html, proposed, now=None):
    now = now or dt.datetime.now(SGT)
    ended = re.findall(r'<p[^>]*>\s*([A-Z]+ \d{4} [12](?:st|nd) Open Bidding Exercise) has ended on (\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}) hrs\s*</p>', html)
    headings = list(re.finditer(r'<h2[^>]*>\s*Results for ([A-Z]+ \d{4} [12](?:st|nd) Open Bidding Exercise)\s*</h2>', html))
    if len(ended) != 1 or len(headings) != 1 or ended[0][0] != headings[0][1]:
        raise ValueError("LTA completed exercise ambiguous")
    label, stamp = ended[0]
    month, year, bid = label.split()[:3]
    key = dt.datetime.strptime(month + " " + year, "%B %Y").strftime("%Y-%m")
    closed = dt.datetime.strptime(stamp, "%d/%m/%Y %H:%M:%S").replace(tzinfo=SGT)
    if closed > now or closed.strftime("%Y-%m") != key or proposed["exercise"] != {"month":key,"bidding_no":int(bid[0])}:
        raise ValueError("LTA exercise timing mismatch")
    table = re.search(r'<table\b[^>]*>(.*?)</table>', html[headings[0].end():], re.S)
    if not table:
        raise ValueError("LTA result table missing")
    def cells(row, tag):
        return [unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'<'+tag+r'\b[^>]*>(.*?)</'+tag+r'>', row, re.S)]
    rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', table[1], re.S)
    if not rows or cells(rows[0], "th")[:3] != ["Category","Quota","QP($)"]:
        raise ValueError("LTA result table layout changed")
    premiums = {}
    for row in rows[1:]:
        c = cells(row, "td")
        if c and c[0] in ("A","B"):
            if len(c)<4 or c[0] in premiums or not re.fullmatch(r'\d+',c[3]):
                raise ValueError("LTA premium ambiguous")
            premiums[c[0]] = int(c[3])
    if premiums != proposed["premiums_sgd"]:
        raise ValueError("LTA premiums mismatch")
    return closed.isoformat()

def fetch_verify(proposed):
    with urllib.request.urlopen(URL, timeout=25) as response:
        if response.geturl() != URL:
            raise ValueError("Unexpected LTA redirect")
        raw = response.read(2000001)
    if len(raw)>2000000:
        raise ValueError("LTA response too large")
    return verify(raw.decode("utf-8"), proposed)
