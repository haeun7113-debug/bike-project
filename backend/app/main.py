from pathlib import Path
from datetime import datetime
from collections import defaultdict
import csv
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from .database import settings, get_engine
from .auth import COOKIE, analysis_user, router, current
from .admin import check_analysis_permission, menu_router, router as admin_router
app = FastAPI(title='공공자전거 재배치 분석 API')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173'], allow_methods=['GET','POST','PATCH','PUT','DELETE','OPTIONS'], allow_headers=['Content-Type','X-CSRF-Token'], allow_credentials=True)
app.include_router(router)
app.include_router(admin_router)
app.include_router(menu_router)
@app.exception_handler(HTTPException)
async def http_error(request, exc):
    response = JSONResponse(
        status_code=exc.status_code,
        content=exc.detail if isinstance(exc.detail, dict) else {'code': 'HTTP_ERROR', 'message': str(exc.detail)},
        headers={'Cache-Control': 'no-store'},
    )
    if exc.status_code == 401 and isinstance(exc.detail, dict) and exc.detail.get('code') == 'AUTH_REQUIRED':
        response.delete_cookie(COOKIE, path='/api', httponly=True, samesite='lax', secure=settings.cookie_secure)
    return response
DATA = Path(__file__).resolve().parents[1]/'data'
@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(status_code=400, content={'code':'INVALID_INPUT','message':'입력값을 확인하세요','field':str(exc.errors()[0]['loc'][-1])})
@app.exception_handler(Exception)
async def internal_error(request, exc):
    return JSONResponse(status_code=500, content={'code':'INTERNAL_ERROR','message':'서버 내부 오류가 발생했습니다'})
def load():
    if settings.data_source == 'db':
        with get_engine().connect() as conn:
            rows = [dict(r) for r in conn.execute(text('SELECT * FROM station_hourly')).mappings()]
    else:
        with (DATA/'station_hourly.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    for r in rows:
        for k in ('station_id','region_id'): r[k]=str(r[k])
        for k in ('period_start','period_end','hour_start'): r[k]=str(r[k])
        for k in ('checkout_count','return_count','net_outflow_count','capacity'): r[k]=int(r[k])
    return rows
AnalysisMenu = Literal['dashboard', 'stations', 'comparison']

@app.get('/api/periods')
def periods(response: Response, menu: AnalysisMenu = 'dashboard', user=Depends(analysis_user)):
    check_analysis_permission(menu, user)
    response.headers['Cache-Control'] = 'no-store'
    rows=load()
    return {'periods':sorted({r['period_start'] for r in rows}), 'regions':sorted({r['region_name'] for r in rows}), 'source':settings.data_source}
def aggregate(period_start:str='2026-06-01 07:00:00', region:str='', station:str=''):
    rows=load(); base=[r for r in rows if r['period_start']==period_start]; selected=[r for r in base if (not region or r['region_name']==region) and (not station or r['station_id']==station)]
    hours=defaultdict(lambda:dict(checkout_count=0,return_count=0,net_outflow_count=0)); stations={}
    for r in selected:
        s=stations.setdefault(r['station_id'],{k:r[k] for k in ('station_id','station_name','region_name','capacity')} | dict(checkout_count=0,return_count=0,net_outflow_count=0))
        for k in ('checkout_count','return_count','net_outflow_count'):
            s[k]+=r[k];hours[r['hour_start']][k]+=r[k]
    ranked=sorted(stations.values(),key=lambda r:(-r['net_outflow_count'],r['station_id']))
    return {'available':bool(base),'period_start':period_start,'period_end':base[0]['period_end'] if base else None,'uploaded_at':None,'source':settings.data_source,'checkout_count':sum(r['checkout_count'] for r in ranked),'net_outflow_count':sum(r['net_outflow_count'] for r in ranked),'hours':[dict(hour_start=h,**v) for h,v in sorted(hours.items())],'stations':ranked}
@app.get('/api/analysis')
def analysis(response: Response, period_start: str = '2026-06-01 07:00:00', region: str = '',
             station: str = '', user=Depends(current)):
    check_analysis_permission('dashboard', user)
    if station:
        check_analysis_permission('stations', user)
    response.headers['Cache-Control'] = 'no-store'
    result = aggregate(period_start, region, station)
    result['stations'] = result['stations'][:10]
    return result

@app.get('/api/stations')
def station_list(response: Response, period_start: str = '2026-06-01 07:00:00', region: str = '',
                 station: str = '', user=Depends(analysis_user)):
    check_analysis_permission('stations', user)
    response.headers['Cache-Control'] = 'no-store'
    result = aggregate(period_start, region, station)
    return {key: result[key] for key in ('available', 'period_end', 'stations')}

@app.get('/api/comparison')
def comparison(response: Response, period_start: str = '2026-06-01 07:00:00', region: str = '',
               station: str = '', user=Depends(analysis_user)):
    check_analysis_permission('comparison', user)
    response.headers['Cache-Control'] = 'no-store'
    result = aggregate(period_start, region, station)
    return {
        'available': result['available'],
        'period_end': result['period_end'],
        'has_data': bool(result['stations']),
        'hours': [
            {key: hour[key] for key in ('hour_start', 'net_outflow_count')} for hour in result['hours']
        ],
    }

@app.get('/api/stations/{station_id}')
def detail(station_id: str, response: Response, period_start: str = '2026-06-01 07:00:00',
           region: str = '', user=Depends(analysis_user)):
    check_analysis_permission('stations', user)
    response.headers['Cache-Control'] = 'no-store'
    result = aggregate(period_start, region, station_id)
    if not result['stations']: raise HTTPException(404,'조건에 맞는 데이터가 없습니다')
    return {'station':result['stations'][0],'hours':result['hours']}
