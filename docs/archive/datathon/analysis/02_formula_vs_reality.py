import pandas as pd, numpy as np
U='/mnt/user-data/uploads/'
ms=pd.read_csv(U+'0a499636-monthly_summary.csv',dtype={'month':str}).sort_values(['account_id','month']).reset_index(drop=True)
g=ms.groupby('account_id')
ms['I']=g.money_in.transform('median'); ms['S']=g.money_out.transform('median')
ms['low']=(ms.money_in<=0.55*ms.I)&(ms.I>0)
prev=g.low.shift(1).fillna(False); nxt=g.low.shift(-1).fillna(False)
# months inside a >=2-month shock
ms['inshock']=ms.low&(prev|nxt)
s=ms[ms.inshock]
print("Spending in shock months vs normal median S: median ratio",round((s.money_out/s.S).median(),3))
print("Income in shock months vs I: median ratio",round((s.money_in/s.I).median(),3))
# what the judges' formula would predict for a 2-month EI-like shock: balance drop = 2*(S-0.55I)
# compare predicted vs actual balance change over the shock
ms['bal_prev']=g.month_end_balance.shift(1)
starts=ms[ms.inshock & ~prev.astype(bool)].index
rows=[]
for i in starts:
    a=ms.at[i,'account_id']; j=i
    while j<len(ms) and ms.at[j,'account_id']==a and ms.at[j,'inshock']: j+=1
    seg=ms.loc[i:j-1]
    if pd.isna(ms.at[i,'bal_prev']): continue
    actual=seg.month_end_balance.iloc[-1]-ms.at[i,'bal_prev']
    pred=-(len(seg)*seg.S.iloc[0]-seg.money_in.sum())
    rows.append((actual,pred,len(seg)))
r=pd.DataFrame(rows,columns=['actual','pred','n'])
print("events:",len(r)," median actual balance change",round(r.actual.median()),"  median formula-predicted change",round(r.pred.median()))
print("share where real outcome was better than formula predicted:",round((r.actual>r.pred).mean(),3))
