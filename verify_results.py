"""Independently recompute delivered metrics and check split/evaluation contracts."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import (adjusted_rand_score, normalized_mutual_info_score,
    mean_absolute_error, mean_squared_error, r2_score, roc_auc_score,
    average_precision_score, confusion_matrix, f1_score)
from run_experiments import conformal_pvalues

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'output/experiments'


def close(actual,expected):
    assert np.isclose(actual,expected,rtol=1e-8,atol=1e-9),(actual,expected)


def main():
    r=json.loads((OUT/'results.json').read_text('utf-8'))
    checks=[]
    c=pd.read_csv(OUT/'cluster_predictions.csv')
    assert len(c)==600 and c.file.is_unique and c.cluster.nunique()==6
    cm=r['cluster']['metrics'][r['cluster']['primary']]
    close(adjusted_rand_score(c.true_class,c.cluster),cm['ari'])
    close(normalized_mutual_info_score(c.true_class,c.cluster),cm['nmi'])
    close(np.mean(c.true_class==c.mapped_class),cm['accuracy'])
    checks.append('600 cluster rows, six clusters, ARI/NMI/aligned ACC independently reproduced')
    for category in ['hazelnut','zipper']:
        df=pd.read_csv(OUT/f'{category}_predictions.csv')
        m=r['image'][category]['metrics'][r['image'][category]['primary']]
        assert len(df)==r['image'][category]['test_n'] and df.file.is_unique
        close(roc_auc_score(df.label,df.score),m['roc_auc'])
        close(average_precision_score(df.label,df.score),m['average_precision'])
        close(f1_score(df.label,df.prediction),m['f1'])
        assert confusion_matrix(df.label,df.prediction,labels=[0,1]).tolist()==m['confusion_matrix']
        assert np.array_equal((df.normal_knn_pvalue<=.05).astype(int),df.normal_knn_prediction)
    checks.append('Image AUROC/AP/F1/confusion matrices and normal-only decisions reproduced')
    w=pd.read_csv(OUT/'weather_predictions.csv');splits=r['weather']['splits']
    assert w.target_index.min()==splits['validation_end_index']
    assert len(w)==splits['test_targets'] and len(w)+splits['train_targets']+splits['validation_targets']==r['weather']['n']-12-r['weather']['total_excluded_windows']
    assert r['weather']['features']==21 and r['weather']['input_dim']==252
    original=pd.read_csv(ROOT/'weather.csv')
    dates=pd.to_datetime(original.iloc[:,0],format='%Y/%m/%d %H:%M')
    unique=original.loc[~dates.duplicated()].reset_index(drop=True)
    unique_dates=dates.loc[~dates.duplicated()].reset_index(drop=True)
    np.testing.assert_allclose(w.Persistence,unique['CO2 (ppm)'].iloc[w.target_index.to_numpy()-1])
    np.testing.assert_allclose(w.actual_co2,original['CO2 (ppm)'].iloc[w.source_row.to_numpy()])
    assert np.all(w.actual_co2>-999)
    for target in w.target_index:
        differences=np.diff(unique_dates.iloc[target-12:target+1].to_numpy(dtype='datetime64[ns]').astype('int64'))
        assert np.all(differences==pd.Timedelta(minutes=10).value)
    for name,m in r['weather']['metrics'].items():
        close(mean_absolute_error(w.actual_co2,w[name]),m['mae'])
        close(np.sqrt(mean_squared_error(w.actual_co2,w[name])),m['rmse'])
        close(r2_score(w.actual_co2,w[name]),m['r2'])
    checks.append('Weather source-row/target alignment, true 10-minute windows, observed targets, chronological sizes and regression metrics reproduced')
    t=pd.read_csv(OUT/'thyroid_predictions.csv');m=r['thyroid']['metrics'][r['thyroid']['primary']]
    close(roc_auc_score(t.label,t.NormalKNN_score),m['roc_auc'])
    close(average_precision_score(t.label,t.NormalKNN_score),m['average_precision'])
    close(f1_score(t.label,t.prediction),m['f1'])
    assert confusion_matrix(t.label,t.prediction,labels=[0,1]).tolist()==m['confusion_matrix']
    assert np.array_equal((t.pvalue<=.05).astype(int),t.prediction)
    # Exact finite-sample formula, including ties and scores outside calibration range.
    np.testing.assert_allclose(conformal_pvalues([1,2,2,4],[0,2,5]),[1,.8,.2])
    checks.append('Thyroid AUROC/AP/F1/confusion matrix and finite-sample conformal p values reproduced')
    prep=json.loads((ROOT/'output/financeqa/artifacts/preparation.json').read_text('utf-8'))
    import hashlib
    db=ROOT/'FinanceQA/FinanceQA/agent_workspace/data/finance.db'
    assert hashlib.sha256(db.read_bytes()).hexdigest()==prep['database_sha256']
    checks.append('Original finance database unchanged after indexing and read-only tool checks')
    report={'status':'passed','checks':checks}
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
