from fastapi import APIRouter, Depends, HTTPException
from database.connection import ket_noi_db
from backend.routers.auth import kiem_tra_tai_khoan
from backend.ml_advanced.housing_pipeline_v2 import FEATURES, NUMERIC_FEATURES, OUTPUT
from functools import lru_cache
import pandas as pd
import numpy as np
import json
import joblib

router = APIRouter(prefix='/api/housing-ai-v2', dependencies=[Depends(kiem_tra_tai_khoan)])
public_router = APIRouter(prefix='/api/housing-ai-v2')
MODELS = OUTPUT.parent / 'models'

def records(path, *, usecols=None):
    return json.loads(pd.read_csv(path, usecols=usecols).to_json(orient='records', force_ascii=False))

def read(name):
    return json.loads((OUTPUT/name).read_text(encoding='utf-8-sig'))

@lru_cache(maxsize=4)
def model(path):
    return joblib.load(path)

def room(rid):
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(503, 'Không kết nối được dữ liệu')
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT id AS room_id, price, area, floors, bedrooms,
                length, width, district, ward, house_type, legal_status,
                latitude, longitude, location_is_simulated
                FROM rooms WHERE id=%s AND status='da_duyet' AND is_active=TRUE""", (rid,))
            row = cur.fetchone()
            if row is None:
                raise HTTPException(404, 'Không tìm thấy tin đăng')
            r = pd.DataFrame([row], columns=[c[0] for c in cur.description])
            for c in ['price','area','latitude','longitude','floors','bedrooms','length','width']:
                r[c] = pd.to_numeric(r[c], errors='coerce').replace([np.inf,-np.inf],np.nan)
            if not (r.price.iloc[0]>0 and r.area.iloc[0]>0 and 20.55<=r.latitude.iloc[0]<=21.45 and 105.15<=r.longitude.iloc[0]<=106.10):
                raise HTTPException(422, 'Cần giá, diện tích và tọa độ hợp lệ tại Hà Nội')
            cur.execute("""WITH loc AS (SELECT ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography AS g)
                SELECT ST_Distance(g,ST_SetSRID(ST_MakePoint(105.8523,21.0287),4326)::geography)
                FROM loc""", (float(r.longitude.iloc[0]),float(r.latitude.iloc[0])))
            r['center_distance_m']=cur.fetchone()[0]
            counts={'university':'universities_1km','school':'schools_1km','hospital':'hospitals_1km','bus_stop':'bus_stops_1km','park':'parks_1km','metro_station':'metro_stations_1km','flood_point':'flood_points_1km'}
            nearest={'university':'nearest_university_m','hospital':'nearest_hospital_m','metro_station':'nearest_metro_m','flood_point':'nearest_flood_m'}
            cur.execute("""WITH loc AS (SELECT ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography AS g)
                SELECT category, MIN(ST_Distance(geom::geography,g)),
                COUNT(*) FILTER (WHERE ST_DWithin(geom::geography,g,1000))
                FROM osm_pois CROSS JOIN loc WHERE category=ANY(%s) GROUP BY category""",
                (float(r.longitude.iloc[0]),float(r.latitude.iloc[0]),list(counts)))
            stats={c:(d,n) for c,d,n in cur.fetchall()}
            for c,k in counts.items(): r[k]=stats.get(c,(None,0))[1]
            for c,k in nearest.items(): r[k]=float(stats[c][0]) if c in stats and stats[c][0] is not None else np.nan
            r['total_pois_1km']=r[list(counts.values())].sum(axis=1)
            for c in set(FEATURES)-set(NUMERIC_FEATURES):
                r[c]=r[c].fillna('Unknown').astype(str).str.strip().replace('', 'Unknown')
            return r
    finally:
        conn.close()

@router.get('/dashboard')
def dashboard(user: dict = Depends(kiem_tra_tai_khoan)):
    comparison = records(OUTPUT / 'model_comparison.csv') + records(MODELS / 'gwr_comparison.csv')
    room_columns = None if user['role'] == 'quan_tri' else ['room_id', 'district']
    return {
        'summary': read('training_summary.json'),
        'comparison': [row for row in comparison if row['model'] in ('XGBoost', 'LightGBM', 'CatBoost', 'Stacking', 'GWR')],
        'folds': records(OUTPUT / 'fold_metrics.csv') + records(MODELS / 'gwr_fold_metrics.csv'),
        'weights': records(OUTPUT / 'stacking_weights.csv'),
        'anomalies': records(OUTPUT / 'anomalies.csv'),
        'rooms': records(OUTPUT / 'dataset_1000.csv', usecols=room_columns),
    }

@public_router.get('/public-dashboard')
def public_dashboard():
    """Read-only model results for the public room detail explanation."""
    comparison = records(OUTPUT / 'model_comparison.csv') + records(MODELS / 'gwr_comparison.csv')
    return {
        'summary': read('training_summary.json'),
        'comparison': [row for row in comparison if row['model'] in ('XGBoost', 'LightGBM', 'CatBoost', 'Stacking', 'GWR')],
        'folds': records(OUTPUT / 'fold_metrics.csv') + records(MODELS / 'gwr_fold_metrics.csv'),
        'weights': records(OUTPUT / 'stacking_weights.csv'),
        'anomalies': records(OUTPUT / 'anomalies.csv'),
        'rooms': records(OUTPUT / 'dataset_1000.csv', usecols=['room_id', 'district']),
    }

@public_router.get('/rooms/{rid}/predict')
def prediction(rid:int):
    r=room(rid); b=model(OUTPUT/'advanced_models.joblib'); s=b['scale']
    base=np.array([max(0,float(b['models'][n].predict(r[FEATURES])[0])*s) for n in b['model_names']])
    p=dict(zip(b['model_names'],base.tolist()))
    p['Stacking']=max(0,float(b['meta'].predict(base.reshape(1,-1)/s)[0])*s)

    return dict(predictions=p,actual_price=float(r.price.iloc[0]), location_is_simulated=bool(r.location_is_simulated.iloc[0]))

@public_router.get('/rooms/{rid}/anomaly')
def anomaly(rid:int):
    r=room(rid); b=model(OUTPUT/'advanced_models.joblib'); ref=b['reference']; ppm=r.price/r.area
    median=r.district.map(ref['district']).fillna(ref['global']); ratio=ppm/median
    x=r[NUMERIC_FEATURES].copy(); x['log_price']=np.log1p(r.price); x['log_price_m2']=np.log1p(ppm); x['district_price_ratio']=ratio
    score=float(b['anomaly'].decision_function(x)[0]); q=float(ratio.iloc[0]); flag=score<0
    return dict(success=True, anomaly_score=score,is_anomaly=flag,district_price_ratio=q,price_per_m2=float(ppm.iloc[0]),district_median_price_m2=float(median.iloc[0]),warning_type='UNUSUALLY_CHEAP' if flag and q<1 else 'UNUSUALLY_EXPENSIVE' if q>3 else 'ISOLATION_FOREST_ANOMALY' if flag else 'NORMAL')

@public_router.get('/shap/{name}/local/{rid}')
def local(name:str,rid:int):
    import shap
    if name not in ('xgboost','lightgbm','catboost','stacking'): raise HTTPException(404)
    r=room(rid); b=model(OUTPUT/'advanced_models.joblib'); scale=b['scale']
    values=np.zeros(len(FEATURES)); base=0.; adjustment=0.
    names=b['model_names'] if name=='stacking' else [n for n in b['model_names'] if n.lower()==name]
    weights=b['meta'].coef_ if name=='stacking' else [1.]
    if name=='stacking': base=float(b['meta'].intercept_*scale)
    for n,w in zip(names,weights):
        pipe=b['models'][n]; pre=pipe.named_steps['preprocessor']; x=pre.transform(r[FEATURES])
        explainer=shap.TreeExplainer(pipe.named_steps['model'])
        v=np.asarray(explainer.shap_values(x)).reshape(-1)*scale
        k=len(NUMERIC_FEATURES); grouped=list(v[:k]); offset=k
        for cats in pre.named_transformers_['categorical'].named_steps['encoder'].categories_:
            grouped.append(v[offset:offset+len(cats)].sum()); offset+=len(cats)
        raw=float(pipe.predict(r[FEATURES])[0])*scale
        values+=w*np.asarray(grouped); base+=w*float(np.asarray(explainer.expected_value).reshape(-1)[0])*scale
        adjustment+=w*(max(0,raw)-raw)
    raw=base+values.sum()+adjustment; adjustment+=max(0,raw)-raw
    pred=prediction(rid)['predictions']['Stacking' if name=='stacking' else names[0]]
    if not np.isclose(base+values.sum()+adjustment,pred,rtol=1e-4,atol=100):
        raise HTTPException(409,'Không khớp kết quả giải thích')
    total=np.abs(values).sum()
    return json.loads(pd.DataFrame([dict(feature=f,feature_value=r[f].iloc[0],shap_vnd=v,contribution_percent=v/total*100 if total else 0,base_value=base,prediction=pred,clipping_adjustment=adjustment) for f,v in zip(FEATURES,values)]).to_json(orient='records',force_ascii=False))

@router.get('/shap/{name}/summary')
def summary(name:str):
    if name not in ('xgboost','lightgbm','catboost','stacking'): raise HTTPException(404)
    df=pd.read_csv(OUTPUT/'shap'/f'{name}_local.csv')
    ids=pd.read_csv(OUTPUT/'test_200.csv').room_id
    return json.loads(df[df.room_id.isin(ids)][['feature','shap_vnd']].to_json(orient='records'))
