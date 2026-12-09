import pandas as pd, numpy as np, sys
U='/mnt/user-data/uploads/'
ms=pd.read_csv(U+'0a499636-monthly_summary.csv',dtype={'month':str}).sort_values(['account_id','month'])
I=ms.groupby('account_id').money_in.median()
ms['I']=ms.account_id.map(I)
# 1. Real income shocks already in the data: 2+ consecutive months with income <=55% of median
ms['low']=(ms.money_in<=0.55*ms.I)&(ms.I>0)
ev=[]
for a,g in ms.groupby('account_id'):
    low=g.low.values; bal=g.avg_daily_balance.values; neg=g.days_below_zero.values
    i=0
    while i<len(g)-1:
        if low[i] and low[i+1] and (i==0 or not low[i-1]):
            j=i
            while j<len(g) and low[j]: j+=1
            ev.append(dict(acct=a,start=i,length=j-i,start_bal=bal[i-1] if i>0 else bal[i],
                hit_neg=bool(neg[i:j+1].sum()>0)))
            i=j
        else: i+=1
ev=pd.DataFrame(ev)
print("REAL SHOCKS (>=2 consecutive months income<=55% median):",len(ev),"events in",ev.acct.nunique(),"accounts")
print(" length distribution:",ev.length.describe()[['50%','75%','max']].to_dict())
print(" share that went into overdraft during the shock:",round(ev.hit_neg.mean(),3))
# 2. Penalty interest
t=pd.read_csv(U+'transactions.csv',usecols=['account_id','date','purpose','amount','signed_amount','operation'])
pen=t[t.purpose=='penalty interest (negative balance)']
fee=t[t.purpose=='statement fee']
print("\nPENALTY INTEREST: accounts",pen.account_id.nunique(),"total $",round(pen.amount.sum()),"median/acct $",round(pen.groupby('account_id').amount.sum().median()))
print("STATEMENT FEES: accounts",fee.account_id.nunique(),"total $",round(fee.amount.sum()))
# 3. Timing: day of month of income vs lowest balance
t['day']=pd.to_datetime(t.date).dt.day
inc=t[t.signed_amount>0]
big=inc.loc[inc.groupby([inc.account_id,inc.date.str[:7]]).amount.idxmax()]
print("\nPAYDAY: day of month of biggest monthly deposit, quartiles:",big.day.quantile([.25,.5,.75]).to_dict())
bills=t[t.purpose=='household bills']
print("BILLS day of month quartiles:",bills.day.quantile([.25,.5,.75]).to_dict())
# 4. Standing orders: committed share
so=pd.read_csv(U+'6926f8b4-standing_orders.csv')
c=so.groupby('account_id').amount.sum()
share=(c/I.reindex(c.index)).replace([np.inf],np.nan).dropna()
print("\nSTANDING ORDERS: accounts with any",len(c),"; committed/income median",round(share.median(),3),"; share >50%:",round((share>0.5).mean(),3))
print(so.purpose.fillna('other').value_counts().to_dict())
