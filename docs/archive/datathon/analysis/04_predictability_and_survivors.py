import pandas as pd, numpy as np
U='/mnt/user-data/uploads/'
ms=pd.read_csv(U+'0a499636-monthly_summary.csv',dtype={'month':str}).sort_values(['account_id','month']).reset_index(drop=True)
mid=pd.read_csv('mid_events.csv')
g=ms.groupby('account_id')
ms['I']=g.money_in.transform('median'); ms['S']=g.money_out.transform('median')
ms['low']=(ms.money_in<=0.55*ms.I)&(ms.I>0)
ms['pos']=g.cumcount(); ms['cal']=ms.month.str[5:7]
cash=set(mid.acct)
# per-account: cash earners only, months not in first/last
c=ms[ms.account_id.isin(cash)].copy()
c['dip_start']=False
for _,e in mid.iterrows():
    c.loc[(c.account_id==e.acct)&(c.pos==e.pos0),'dip_start']=True
c['nxt']=c.groupby('account_id').dip_start.shift(-1,fill_value=False)  # dip starts next month
base=c.nxt.mean()
print(f"CASH EARNERS: {len(cash)} accounts, {c.account_id.nunique()} ; base rate a dip starts next month: {base:.3f}")
# signal 1: had a dip in same calendar month last year
c['ym']=pd.PeriodIndex(c.month,freq='M')
starts=set(zip(c.account_id[c.dip_start],c.ym[c.dip_start]))
c['same_month_last_year']=[(a,m+1-12) in starts for a,m in zip(c.account_id,c.ym)]
print("P(dip next month | dip started same calendar month last year):",round(c[c.same_month_last_year].nxt.mean(),3),"n",c.same_month_last_year.sum())
# signal 2: number of past dips
c['past_dips']=c.groupby('account_id').dip_start.cumsum()
print(c.groupby(pd.cut(c.past_dips,[-1,0,2,5,100]),observed=True).nxt.agg(['mean','size']).round(3))
# signal 3: income this month below 80% of normal (soft dip)
c['soft']=(c.money_in<0.8*c.I)&~c.low
print("P(dip next | this month soft-low income 55-80%):",round(c[c.soft].nxt.mean(),3))
# seasonality of dip starts
print("\ndip starts by calendar month (share):",(c[c.dip_start].cal.value_counts(normalize=True).sort_index()*100).round(1).to_dict())
# SURVIVORS vs OVERDRAFT
mid['od']=mid.neg>0
ms['bal_prev']=g.month_end_balance.shift(1)
pre=ms.set_index(['account_id','pos'])
mid['buf_months']=[pre.loc[(a,p),'bal_prev']/s if s>0 else np.nan for a,p,s in zip(mid.acct,mid.pos0,mid.S)]
print("\nSURVIVED vs WENT OVERDRAWN (n):",mid.od.value_counts().to_dict())
print(mid.groupby('od')[['out_ratio','inc_ratio','buf_months','L']].median().round(2))
# first-month cut
fm=ms.set_index(['account_id','pos'])
mid['first_month_spend']=[fm.loc[(a,p),'money_out']/s if s>0 else np.nan for a,p,s in zip(mid.acct,mid.pos0,mid.S)]
print(mid.groupby('od').first_month_spend.median().round(2))
for lo,hi in [(0,0.5),(0.5,1),(1,2),(2,99)]:
    sub=mid[mid.buf_months.between(lo,hi,inclusive='left')]
    print(f"buffer {lo}-{hi} months of spending: overdraft rate {sub.od.mean():.3f} (n={len(sub)})")
