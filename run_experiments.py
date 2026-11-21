"""Reproducible experiments. Run from any directory; all paths use --data-root."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import random
import sys
import time

os.environ.setdefault('OMP_NUM_THREADS', '4')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '4')
os.environ.setdefault('MKL_NUM_THREADS', '4')
import numpy as np
import pandas as pd
from PIL import Image
from scipy.fft import dctn
from scipy.ndimage import gaussian_filter, sobel
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.covariance import LedoitWolf
from sklearn.decomposition import PCA
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest, ExtraTreesClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import (adjusted_rand_score, average_precision_score,
    balanced_accuracy_score, confusion_matrix, f1_score, mean_absolute_error,
    mean_squared_error, normalized_mutual_info_score, precision_score,
    r2_score, recall_score, roc_auc_score, roc_curve, silhouette_score)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split
from sklearn.neighbors import LocalOutlierFactor, NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from skimage.color import rgb2gray, rgb2hsv
from skimage.feature import hog, local_binary_pattern
from skimage.transform import resize
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

SEED = 2026
random.seed(SEED)
np.random.seed(SEED)
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':10,
    'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':120,
    'savefig.dpi':180})


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=lambda x:
        x.tolist() if hasattr(x, 'tolist') else float(x)), encoding='utf-8')


def image_features(path):
    """No labels, pretrained weights, or fitted transforms are used here."""
    with Image.open(path) as im:
        rgb = np.asarray(im.convert('RGB').resize((128,128)), dtype=np.float32)/255
    gray = rgb2gray(rgb)
    small = resize(rgb, (16,16), anti_aliasing=True).ravel()
    hsv = rgb2hsv(rgb)
    hist = np.concatenate([np.histogram(hsv[:,:,c],16,(0,1),density=False)[0]
                           / (128*128) for c in range(3)])
    spatial = np.concatenate([np.concatenate((b.mean((0,1)),b.std((0,1))))
        for row in np.split(rgb,4,axis=0) for b in np.split(row,4,axis=1)])
    h = hog(gray, orientations=9, pixels_per_cell=(16,16), cells_per_block=(2,2))
    lbp = local_binary_pattern((gray*255).astype('uint8'),16,2,method='uniform')
    texture = np.histogram(lbp,18,(0,18))[0]/gray.size
    spectrum = dctn(gray, norm='ortho')[:12,:12].ravel()[1:]/128
    # Keep color, shape, texture and spectrum as separate blocks for weighting.
    return [small, hist, spatial, h.astype('float32'), texture, spectrum]


def extract_features(paths, cache, patch=False):
    """Cache key includes path, file size and mtime, to avoid stale features."""
    fingerprint = hashlib.sha256(('patch-v1' if patch else 'global-v1').encode())
    for p in paths:
        st=p.stat()
        fingerprint.update(f'{p.resolve()}:{st.st_size}:{st.st_mtime_ns}'.encode())
    cache=Path(cache)/f'{fingerprint.hexdigest()[:20]}.npz'
    if cache.exists():
        z=np.load(cache)
        return z['features'] if patch else [z[f'b{i}'] for i in range(6)]
    print(f'Extracting {len(paths)} images ({"patch" if patch else "global"})',flush=True)
    if patch:
        values=np.array([patch_features(p) for p in paths],dtype='float32')
        np.savez_compressed(cache,features=values)
        return values
    values=[image_features(p) for p in paths]
    blocks=[np.asarray([x[i] for x in values],dtype='float32') for i in range(6)]
    np.savez_compressed(cache,**{f'b{i}':b for i,b in enumerate(blocks)})
    return blocks


def weighted_features(blocks, fit_indices=None):
    """Fit scaling using training data only; normalize each block's total variance."""
    if fit_indices is None:
        fit_indices=np.arange(len(blocks[0]))
    result=[]
    for block in blocks:
        scaler=StandardScaler().fit(block[fit_indices])
        result.append(scaler.transform(block)/np.sqrt(block.shape[1]))
    return np.concatenate(result,axis=1)


def patch_features(path):
    with Image.open(path) as im:
        a=np.asarray(im.convert('RGB').resize((192,192)),dtype='float32')/255
    gray=rgb2gray(a)
    grad=np.hypot(sobel(gray,0),sobel(gray,1))
    residual=gray-gaussian_filter(gray,3)
    features=[]
    for r in range(12):
        for c in range(12):
            b=a[r*16:(r+1)*16,c*16:(c+1)*16]
            g=gray[r*16:(r+1)*16,c*16:(c+1)*16]
            gr=grad[r*16:(r+1)*16,c*16:(c+1)*16]
            re=residual[r*16:(r+1)*16,c*16:(c+1)*16]
            features.append(np.r_[b.mean((0,1)),b.std((0,1)),
                np.quantile(g,[.1,.25,.5,.75,.9]),gr.mean(),gr.std(),
                re.mean(),re.std(),resize(b,(4,4),anti_aliasing=True).ravel()])
    return np.asarray(features,dtype='float32')


class NormalKNN:
    """Shared normal-only distance model for both image and tabular modalities."""
    def __init__(self,k=5): self.k=k
    def fit(self,x):
        self.scaler=StandardScaler().fit(x)
        self.nn=NearestNeighbors(n_neighbors=self.k,n_jobs=4).fit(self.scaler.transform(x))
        return self
    def score(self,x):
        return self.nn.kneighbors(self.scaler.transform(x))[0].mean(1)


def conformal_pvalues(calibration, scores):
    c=np.sort(np.asarray(calibration))
    # Ties count as >=. Calibration samples are held out from model fitting.
    return (1+len(c)-np.searchsorted(c,scores,side='left'))/(len(c)+1)


def binary_metrics(y,scores,pred):
    return dict(roc_auc=roc_auc_score(y,scores),average_precision=average_precision_score(y,scores),
        f1=f1_score(y,pred,zero_division=0),precision=precision_score(y,pred,zero_division=0),
        recall=recall_score(y,pred,zero_division=0),balanced_accuracy=balanced_accuracy_score(y,pred),
        confusion_matrix=confusion_matrix(y,pred,labels=[0,1]).tolist())


def validation_threshold(y,s):
    thresholds=np.unique(np.r_[s,np.nextafter(s.max(),np.inf)])
    scores=np.array([f1_score(y,s>=t,zero_division=0) for t in thresholds])
    return float(thresholds[np.flatnonzero(scores==scores.max())[-1]])


def save_matrix(matrix,rows,cols,title,path):
    fig,ax=plt.subplots(figsize=(7,5))
    ax.imshow(matrix,cmap='Blues')
    ax.set(xticks=range(len(cols)),yticks=range(len(rows)),xticklabels=cols,yticklabels=rows,
           xlabel='Predicted',ylabel='Actual',title=title)
    plt.setp(ax.get_xticklabels(),rotation=30,ha='right')
    for (i,j),v in np.ndenumerate(matrix):
        ax.text(j,i,str(v),ha='center',va='center',color='white' if v>np.max(matrix)*.55 else '#172c45')
    fig.tight_layout();fig.savefig(path);plt.close(fig)


def cluster_task(root,out,cache):
    start=time.perf_counter()
    paths=sorted((root/'Cluster/Cluster/dataset').glob('*.png'))
    assert len(paths)==600
    blocks=extract_features(paths,cache)
    x=weighted_features(blocks)
    pca=PCA(n_components=60,random_state=SEED).fit(x)
    z=pca.transform(x)
    raw=PCA(n_components=40,random_state=SEED).fit_transform(StandardScaler().fit_transform(blocks[0]))
    predictions={
        'RGB_PCA_KMeans':KMeans(6,n_init=30,random_state=SEED).fit_predict(raw),
        'MultiFeature_KMeans':KMeans(6,n_init=50,random_state=SEED).fit_predict(z),
        'MultiFeature_Ward':AgglomerativeClustering(n_clusters=6).fit_predict(z),
        'MultiFeature_GMM':GaussianMixture(6,covariance_type='diag',n_init=5,random_state=SEED).fit_predict(z)}
    silhouettes={name:float(silhouette_score(raw if name.startswith('RGB') else z,pred))
                  for name,pred in predictions.items()}
    # Fix primary model before reading any ground truth.
    primary=max((k for k in predictions if k.startswith('Multi')),key=silhouettes.get)
    labels=json.loads((root/'Cluster/Cluster/cluster_labels.json').read_text())
    classes=sorted(set(labels.values()))
    y=np.array([classes.index(labels[p.name]) for p in paths])
    metrics={}
    mappings={}
    for name,pred in predictions.items():
        counts=confusion_matrix(y,pred,labels=range(6))
        row,col=linear_sum_assignment(-counts)
        mapping={int(c):int(r) for r,c in zip(row,col)}
        mapped=np.array([mapping[int(v)] for v in pred])
        metrics[name]=dict(ari=adjusted_rand_score(y,pred),nmi=normalized_mutual_info_score(y,pred),
            accuracy=float(np.mean(mapped==y)),silhouette=silhouettes[name],
            confusion_matrix=confusion_matrix(y,mapped).tolist())
        mappings[name]=mapping
    pred=predictions[primary]
    pd.DataFrame({'file':[p.name for p in paths],'cluster':pred,'true_class':[labels[p.name] for p in paths],
        'mapped_class':[classes[mappings[primary][int(v)]] for v in pred]}).to_csv(out/'cluster_predictions.csv',index=False)
    save_matrix(np.array(metrics[primary]['confusion_matrix']),classes,classes,'Clustering (Hungarian alignment)',out/'figures/cluster_confusion.png')
    fig,ax=plt.subplots(figsize=(7,5))
    for i in range(6):
        ax.scatter(z[pred==i,0],z[pred==i,1],s=12,alpha=.7,label=f'Cluster {i}')
    ax.set(xlabel='Principal component 1',ylabel='Principal component 2',title='Unsupervised image clusters')
    ax.legend(fontsize=8);fig.tight_layout();fig.savefig(out/'figures/cluster_pca.png');plt.close(fig)
    fig,axes=plt.subplots(6,5,figsize=(9,10))
    for k in range(6):
        ids=np.flatnonzero(pred==k)
        center=z[ids].mean(0)
        chosen=ids[np.argsort(np.linalg.norm(z[ids]-center,axis=1))[:5]]
        for j,idx in enumerate(chosen):
            with Image.open(paths[idx]) as im: axes[k,j].imshow(im)
            axes[k,j].set_title(f'C{k}: {paths[idx].name}',fontsize=8);axes[k,j].axis('off')
    fig.tight_layout();fig.savefig(out/'figures/cluster_examples.png');plt.close(fig)
    return dict(n=len(paths),feature_dim=x.shape[1],pca_dim=60,pca_variance=float(pca.explained_variance_ratio_.sum()),
        primary=primary,selection='maximum silhouette among three multi-feature methods; labels used only afterwards',
        metrics=metrics,classes=classes,elapsed_seconds=time.perf_counter()-start)


def image_anomaly_task(root,out,cache):
    start=time.perf_counter()
    base=root/'Image_Anomaly_Detection/Image_Anomaly_Detection'
    results={}; roc_data=[]; example_rows=[]
    for category in ['hazelnut','zipper']:
        train=sorted((base/category/'train/good').glob('*.png'))+sorted((base/category/'train/bad').glob('*.png'))
        y=np.r_[np.zeros(200,dtype=int),np.ones(50,dtype=int)]
        fit,val=train_test_split(np.arange(250),test_size=.2,stratify=y,random_state=SEED)
        test=sorted((base/category/'test').glob('*.png'))
        paths=train+test
        blocks=extract_features(paths,cache)
        all_x=weighted_features(blocks,fit)
        pca=PCA(n_components=80,random_state=SEED).fit(all_x[fit])
        all_x=pca.transform(all_x)
        candidates=[]
        fitted=[]
        for c in [.1,1,10,100]:
            model=SVC(C=c,gamma='scale',class_weight='balanced').fit(all_x[fit],y[fit])
            s=model.decision_function(all_x[val]); threshold=validation_threshold(y[val],s)
            candidates.append(dict(name=f'SVM_C{c:g}',validation_auc=roc_auc_score(y[val],s),
                validation_f1=f1_score(y[val],s>=threshold),threshold=threshold))
            fitted.append((model,threshold))
        tree=ExtraTreesClassifier(n_estimators=400,min_samples_leaf=2,class_weight='balanced',random_state=SEED,n_jobs=4)
        tree.fit(all_x[fit],y[fit]);s=tree.predict_proba(all_x[val])[:,1]
        t=validation_threshold(y[val],s)
        candidates.append(dict(name='ExtraTrees',validation_auc=roc_auc_score(y[val],s),validation_f1=f1_score(y[val],s>=t),threshold=t))
        fitted.append((tree,t))
        selected=max(range(len(candidates)),key=lambda i:(candidates[i]['validation_auc'],candidates[i]['validation_f1']))
        primary=candidates[selected]['name']
        # The held-out validation set determines both model and decision threshold.
        pred_scores={}
        for info,(model,t) in zip(candidates,fitted):
            scores=model.predict_proba(all_x[250:])[:,1] if hasattr(model,'predict_proba') else model.decision_function(all_x[250:])
            pred_scores[info['name']]=(scores,(scores>=t).astype(int))
        normal_fit=fit[y[fit]==0];normal_cal=val[y[val]==0]
        # Same normal-only 5-NN + held-out conformal calibration as task 4.
        normal_x=weighted_features(blocks,normal_fit)
        normal_pca=PCA(n_components=60,random_state=SEED).fit(normal_x[normal_fit])
        normal_x=normal_pca.transform(normal_x)
        knn=NormalKNN(5).fit(normal_x[normal_fit])
        cal_scores=knn.score(normal_x[normal_cal]);scores=knn.score(normal_x[250:])
        pv=conformal_pvalues(cal_scores,scores)
        pred_scores['NormalKNN_conformal']=(scores,(pv<=.05).astype(int))
        # Read test labels only after all models, settings and thresholds are fixed.
        labels=json.loads((base/'image_anomaly_labels.json').read_text())
        yt=np.array([int(labels[f'{category}/test/{p.name}']['label']=='bad') for p in test])
        metrics={name:binary_metrics(yt,s,p) for name,(s,p) in pred_scores.items()}
        scores,pred=pred_scores[primary]
        pd.DataFrame({'file':[f'{category}/test/{p.name}' for p in test], 'label':yt,
            'score':scores,'prediction':pred,'normal_knn_score':pred_scores['NormalKNN_conformal'][0],
            'normal_knn_pvalue':pv,'normal_knn_prediction':pred_scores['NormalKNN_conformal'][1]}).to_csv(out/f'{category}_predictions.csv',index=False)
        save_matrix(np.array(metrics[primary]['confusion_matrix']),['normal','anomaly'],['normal','anomaly'],f'{category}: {primary}',out/f'figures/{category}_confusion.png')
        roc_data.append((category,yt,{primary:scores,'Normal-only kNN':pred_scores['NormalKNN_conformal'][0]}))
        errors=np.flatnonzero(pred!=yt)
        chosen=list(errors[:3])+list(np.argsort(scores)[-3:][::-1])
        example_rows.extend((category,test[i],int(yt[i]),int(pred[i]),float(scores[i])) for i in dict.fromkeys(chosen))
        results[category]=dict(train_n=250,fit_normal=160,fit_anomaly=40,validation_normal=40,validation_anomaly=10,
            test_n=len(test),test_anomaly_n=int(yt.sum()),primary=primary,candidates=candidates,metrics=metrics,
            normal_only_calibration_n=len(normal_cal),pca_fit='training fit partition only')
        print(f'Image anomaly {category}: {primary}, AUROC={metrics[primary]["roc_auc"]:.4f}',flush=True)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for ax,(cat,y,methods) in zip(axes,roc_data):
        for name,s in methods.items():
            fpr,tpr,_=roc_curve(y,s);ax.plot(fpr,tpr,label=f'{name}: {roc_auc_score(y,s):.3f}')
        ax.plot([0,1],[0,1],'--',color='.6');ax.set(xlabel='False positive rate',ylabel='True positive rate',title=cat);ax.legend(fontsize=8)
    fig.tight_layout();fig.savefig(out/'figures/image_roc.png');plt.close(fig)
    fig,axes=plt.subplots(2,6,figsize=(12,5))
    for ax in axes.ravel(): ax.axis('off')
    for ax,(cat,p,y,pr,s) in zip(axes.ravel(),example_rows):
        with Image.open(p) as im:ax.imshow(im)
        ax.set_title(f'{cat}: {p.name}\ntrue={y}, pred={pr}, s={s:.2f}',fontsize=8)
    fig.tight_layout();fig.savefig(out/'figures/image_examples.png');plt.close(fig)
    results['elapsed_seconds']=time.perf_counter()-start
    return results


def regression_metrics(y,p):
    return dict(mae=mean_absolute_error(y,p),rmse=float(np.sqrt(mean_squared_error(y,p))),r2=r2_score(y,p))


def weather_task(root,out,cache):
    start=time.perf_counter()
    df=pd.read_csv(root/'weather.csv')
    dates=pd.to_datetime(df.iloc[:,0],format='%Y/%m/%d %H:%M',errors='raise')
    original_n=len(df)
    duplicate_dates=int(dates.duplicated().sum())
    original_irregular=int((dates.diff().dropna()!=pd.Timedelta(minutes=10)).sum())
    source_rows=np.arange(original_n)
    keep=~dates.duplicated(keep='first')
    source_rows=source_rows[keep]
    df=df.loc[keep].reset_index(drop=True)
    dates=dates.loc[keep].reset_index(drop=True)
    assert dates.is_monotonic_increasing and dates.is_unique
    raw=df.iloc[:,1:].apply(pd.to_numeric,errors='coerce')
    n=len(raw);train_end=int(n*.6);val_end=int(n*.8)
    missing_before=int(raw.isna().sum().sum())
    sentinel_counts={c:int((raw[c]<=-999).sum()) for c in raw if (raw[c]<=-999).any()}
    raw=raw.mask(raw<=-999)
    # Forward fill is causal. Remaining leading missing values use train medians.
    cleaned=raw.ffill()
    medians=cleaned.iloc[:train_end].median()
    cleaned=cleaned.fillna(medians)
    assert cleaned.notna().all().all()
    target=raw.columns.get_loc('CO2 (ppm)')
    values=cleaned.to_numpy(dtype='float64')
    scaler=StandardScaler().fit(values[:train_end])
    scaled=scaler.transform(values)
    # Window [t-12, t) predicts target[t]; every source index is strictly < t.
    times=np.arange(12,n)
    intervals=np.diff(dates.astype('int64').to_numpy())
    expected_interval=pd.Timedelta(minutes=10).value
    # pandas may store datetime64[us]; convert explicitly to ns before comparison.
    interval_ns=np.diff(dates.to_numpy(dtype='datetime64[ns]').astype('int64'))
    continuous=np.array([np.all(interval_ns[t-12:t]==expected_interval) for t in times])
    target_observed=raw.iloc[times,target].notna().to_numpy()
    missing_target_exclusions=int((~target_observed).sum())
    gap_window_exclusions=int((~continuous).sum())
    times=times[continuous & target_observed]
    windows=np.array([scaled[t-12:t].reshape(-1) for t in times])
    y=values[times,target];last=values[times-1,target]
    train=times<train_end;val=(times>=train_end)&(times<val_end);test=times>=val_end
    candidates=[];fitted=[]
    for alpha in [.1,1,10,100,1000,10000]:
        m=Ridge(alpha=alpha).fit(windows[train],y[train]-last[train])
        pv=last[val]+m.predict(windows[val])
        candidates.append(dict(name=f'Ridge_alpha{alpha:g}',validation=regression_metrics(y[val],pv)))
        fitted.append(m)
    # A nonlinear residual model sees all 12 x 21 lagged features.
    for leaves in [7,15]:
        m=HistGradientBoostingRegressor(max_iter=180,max_leaf_nodes=leaves,learning_rate=.05,
            l2_regularization=10,min_samples_leaf=40,early_stopping=False,random_state=SEED)
        m.fit(windows[train],y[train]-last[train])
        pv=last[val]+m.predict(windows[val])
        candidates.append(dict(name=f'HistGB_leaves{leaves}',validation=regression_metrics(y[val],pv)))
        fitted.append(m)
    best=min(range(len(candidates)),key=lambda i:candidates[i]['validation']['rmse'])
    primary=candidates[best]['name']
    # Keep the model trained on 60%; no refit avoids a threshold/preprocess mismatch.
    prediction={'Persistence':last[test], 'WindowMean':values[np.maximum(0,times[test,None]-np.arange(1,13)),target].mean(1)}
    for info,m in zip(candidates,fitted):prediction[info['name']]=last[test]+m.predict(windows[test])
    metrics={name:regression_metrics(y[test],p) for name,p in prediction.items()}
    pd.DataFrame({'target_index':times[test],'source_row':source_rows[times[test]],'date':dates.iloc[times[test]].astype(str).to_numpy(),
        'actual_co2':y[test],**prediction}).to_csv(out/'weather_predictions.csv',index=False)
    p=prediction[primary];err=p-y[test]
    perday=pd.DataFrame({'date':dates.iloc[times[test]].dt.date.to_numpy(),'ae':abs(err),'se':err**2})
    perday=perday.groupby('date').agg(mae=('ae','mean'),rmse=('se',lambda v:np.sqrt(np.mean(v))))
    perday.to_csv(out/'weather_daily_errors.csv')
    fig,axes=plt.subplots(2,1,figsize=(10,6),gridspec_kw={'height_ratios':[2,1]})
    d=dates.iloc[times[test]].to_numpy()
    axes[0].plot(d,y[test],label='Observed',lw=.8);axes[0].plot(d,p,label=primary,lw=.8,alpha=.8)
    axes[0].set(ylabel='CO2 (ppm)',title='One-step forecast on the chronological test period');axes[0].legend()
    axes[1].plot(d,err,lw=.6,color='#b54c34');axes[1].axhline(0,color='.4',lw=.7);axes[1].set(ylabel='Error (ppm)',xlabel='Date')
    fig.autofmt_xdate();fig.tight_layout();fig.savefig(out/'figures/weather_forecast.png');plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    axes[0].scatter(y[test],p,s=3,alpha=.3);limits=[min(y[test].min(),p.min()),max(y[test].max(),p.max())]
    axes[0].plot(limits,limits,'--',color='.5');axes[0].set(xlabel='Observed CO2 (ppm)',ylabel='Predicted CO2 (ppm)')
    axes[1].hist(err,bins=60,color='#287c8e');axes[1].set(xlabel='Forecast error (ppm)',ylabel='Count')
    fig.tight_layout();fig.savefig(out/'figures/weather_errors.png');plt.close(fig)
    return dict(n=n,original_n=original_n,features=raw.shape[1],window=12,input_dim=windows.shape[1],missing_cells=missing_before,
        sentinel_counts=sentinel_counts,duplicate_dates=duplicate_dates,duplicate_rows_removed=duplicate_dates,
        irregular_intervals=original_irregular,missing_target_exclusions=missing_target_exclusions,
        gap_window_exclusions=gap_window_exclusions,total_excluded_windows=int(n-12-len(times)),
        splits=dict(train_targets=int(train.sum()),validation_targets=int(val.sum()),test_targets=int(test.sum()),
            train_end_index=train_end,validation_end_index=val_end,
            train_end=str(dates.iloc[train_end-1]),validation_start=str(dates.iloc[train_end]),
            test_start=str(dates.iloc[val_end]),test_end=str(dates.iloc[-1])),
        primary=primary,selection='validation RMSE only',candidates=candidates,metrics=metrics,
        persistence_improvement_percent=100*(metrics['Persistence']['rmse']-metrics[primary]['rmse'])/metrics['Persistence']['rmse'],
        elapsed_seconds=time.perf_counter()-start)


def thyroid_task(root,out,cache):
    start=time.perf_counter()
    train=pd.read_csv(root/'thyroid/thyroid/train-set.csv')
    test=pd.read_csv(root/'thyroid/thyroid/test-set.csv')
    x=train.to_numpy();xt=test[train.columns].to_numpy()
    fit,cal=train_test_split(np.arange(len(x)),test_size=.2,random_state=SEED)
    imputer=SimpleImputer(strategy='median').fit(x[fit])
    scaler=StandardScaler().fit(imputer.transform(x[fit]))
    xf=scaler.transform(imputer.transform(x[fit]));xc=scaler.transform(imputer.transform(x[cal]));xs=scaler.transform(imputer.transform(xt))
    models={}
    knn=NormalKNN(5).fit(xf);models['NormalKNN']=(knn.score(xc),knn.score(xs))
    lof=LocalOutlierFactor(n_neighbors=20,novelty=True,n_jobs=4).fit(xf)
    models['LOF']=(-lof.score_samples(xc),-lof.score_samples(xs))
    iso=IsolationForest(n_estimators=400,max_samples='auto',random_state=SEED,n_jobs=4).fit(xf)
    models['IsolationForest']=(-iso.score_samples(xc),-iso.score_samples(xs))
    cov=LedoitWolf().fit(xf);models['ShrinkageMahalanobis']=(cov.mahalanobis(xc),cov.mahalanobis(xs))
    # Method and alpha are fixed a priori, never selected using disease labels.
    primary='NormalKNN';alpha=.05
    calibrated={name:(s,conformal_pvalues(c,s)) for name,(c,s) in models.items()}
    y=test['label'].astype(int).to_numpy()
    metrics={name:binary_metrics(y,s,(p<=alpha).astype(int)) for name,(s,p) in calibrated.items()}
    scores,pv=calibrated[primary];pred=(pv<=alpha).astype(int)
    pd.DataFrame({'test_row':np.arange(len(xt)),'label':y,
        **{f'{name}_score':s for name,(s,p) in calibrated.items()},'pvalue':pv,'prediction':pred}).to_csv(out/'thyroid_predictions.csv',index=False)
    save_matrix(np.array(metrics[primary]['confusion_matrix']),['healthy','disease'],['healthy','disease'],f'Thyroid: {primary}, alpha={alpha}',out/'figures/thyroid_confusion.png')
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for name,(s,p) in calibrated.items():
        fpr,tpr,_=roc_curve(y,s);axes[0].plot(fpr,tpr,label=f'{name}: {roc_auc_score(y,s):.3f}')
    axes[0].plot([0,1],[0,1],'--',color='.5');axes[0].set(xlabel='False positive rate',ylabel='True positive rate',title='Normal-only disease detection');axes[0].legend(fontsize=8)
    for k,name in [(0,'healthy'),(1,'disease')]:
        axes[1].hist(np.log1p(scores[y==k]),bins=35,density=True,alpha=.55,label=name)
    axes[1].set(xlabel='log(1 + anomaly score)',ylabel='Density');axes[1].legend()
    fig.tight_layout();fig.savefig(out/'figures/thyroid_roc_scores.png');plt.close(fig)
    sensitivity=[]
    for a in [.01,.025,.05,.1]:
        sensitivity.append(dict(alpha=a,**binary_metrics(y,scores,(pv<=a).astype(int))))
    return dict(train_n=len(train),test_n=len(test),features=len(train.columns),fit_n=len(fit),calibration_n=len(cal),
        disease_n=int(y.sum()),disease_prevalence=float(y.mean()),train_missing=int(train.isna().sum().sum()),
        primary=primary,alpha=alpha,selection='5-NN and alpha=.05 fixed before test labels; alternatives descriptive only',
        metrics=metrics,alpha_sensitivity=sensitivity,elapsed_seconds=time.perf_counter()-start)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data-root',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parent/'output/experiments')
    parser.add_argument('--task',choices=['all','cluster','image','weather','thyroid'],default='all')
    args=parser.parse_args();root=args.data_root.resolve();out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True);(out/'figures').mkdir(exist_ok=True)
    cache=root/'tmp/features';cache.mkdir(parents=True,exist_ok=True)
    results_path=out/'results.json'
    results=json.loads(results_path.read_text('utf-8')) if results_path.exists() else {}
    tasks={'cluster':cluster_task,'image':image_anomaly_task,'weather':weather_task,'thyroid':thyroid_task}
    for name,fun in tasks.items():
        if args.task in ['all',name]:
            print(f'RUN {name}',flush=True)
            results[name]=fun(root,out,cache)
            write_json(results_path,results)
            print(f'DONE {name} ({results[name].get("elapsed_seconds",0):.1f}s)',flush=True)
    versions={}
    for pkg in ['numpy','scipy','pandas','scikit-learn','scikit-image','Pillow','matplotlib','python-docx','PyMuPDF','reportlab']:
        versions[pkg]=importlib.metadata.version(pkg)
    write_json(out/'environment.json',dict(seed=SEED,python=sys.version,platform=platform.platform(),packages=versions,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        data_root=str(root),results_file=str(results_path)))
    locked={dist.metadata['Name']:dist.version for dist in importlib.metadata.distributions()}
    (root/'requirements-lock.txt').write_text('\n'.join(f'{k}=={v}' for k,v in sorted(locked.items(),key=lambda item:item[0].lower()))+'\n',encoding='utf-8')


if __name__=='__main__': main()
