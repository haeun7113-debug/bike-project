from pathlib import Path
import csv
from sqlalchemy import text
from app.database import get_engine
with (Path(__file__).parent/'data/station_hourly.csv').open(encoding='utf-8-sig') as f:
    rows=list(csv.DictReader(f))
if not rows: raise ValueError('집계 파일이 비어 있습니다')
periods={(r['period_start'],r['period_end']) for r in rows}
with get_engine().begin() as conn:
    for start,end in periods:
        conn.execute(text('DELETE FROM station_hourly WHERE period_start=:s AND period_end=:e'),dict(s=start,e=end))
    keys=list(rows[0]); expected='period_start period_end region_id region_name station_id station_name hour_start checkout_count return_count net_outflow_count capacity'.split()
    if keys!=expected: raise ValueError('CSV 헤더 불일치')
    conn.execute(text('INSERT INTO station_hourly ('+','.join(keys)+') VALUES ('+','.join(':'+k for k in keys)+')'),rows)
print(f'{len(rows)} rows imported')
