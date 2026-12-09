import pandas as pd, numpy as np
U='/mnt/user-data/uploads/'
ms=pd.read_csv(U+'0a499636-monthly_summary.csv',dtype={'month':str}).sort_values(['account_id','month']).reset_index(drop=True)
g=ms.groupby('account_id')
for c in ['money_in','money_out','transfers_in','cash_deposits','pension_in','household_bills','insurance','loan_payments','cash_withdrawals_genuine','card_withdrawals','transfers_out_other']:
    ms['med_'+c]=g[c].transform('median')
ms['low']=(ms.money_in<=0.55*ms.med_money_in)&(ms.med_money_in>0)
prev=g.low.shift(1,fill_value=False); nxt=g.low.shift(-1,fill_value=False)
ms['inshock']=ms.low&(prev|nxt)
ms['pos']=g.cumcount(); ms['n']=g.month.transform('size')
# event segmentation
ms['start']=ms.inshock&~prev
ms['eid']=ms.start.cumsum().where(ms.inshock)
ev=ms[ms.inshock].groupby('eid').agg(acct=('account_id','first'),m0=('month','first'),m1=('month','last'),L=('month','size'),
   pos0=('pos','first'),pos1=('pos','last'),n=('n','first'),inc=('money_in','sum'),out=('money_out','sum'),
   I=('med_money_in','first'),S=('med_money_out','first'),neg=('days_below_zero','sum'))
ev['at_start']=ev.pos0==0; ev['at_end']=ev.pos1==ev.n-1
ev['inc_ratio']=ev.inc/(ev.L*ev.I); ev['out_ratio']=ev.out/(ev.L*ev.S)
print("events",len(ev))
print("where in account life: first months",ev.at_start.mean().round(3),"| last months",ev.at_end.mean().round(3),"| middle",(~ev.at_start&~ev.at_end).mean().round(3))
# income type of account
acc=ms.groupby('account_id')[['transfers_in','cash_deposits','pension_in','money_in']].sum()
acc['type']=np.select([acc.pension_in/acc.money_in>0.3, acc.transfers_in/acc.money_in>0.5],['pension','transfer (salary-like)'],'cash earner')
ev['type']=ev.acct.map(acc.type)
print("\nby account income type (all accounts share vs shock events share):")
print(pd.concat([acc.type.value_counts(normalize=True).rename('all_accts'),ev.type.value_counts(normalize=True).rename('events')],axis=1).round(3))
mid=ev[~ev.at_start&~ev.at_end]
print("\nMIDDLE-of-life events:",len(mid),"| median income ratio",mid.inc_ratio.median().round(3),"| median spending ratio",mid.out_ratio.median().round(3))
print(mid.groupby('type')[['inc_ratio','out_ratio']].median().round(3).assign(n=mid.type.value_counts()))
# deeper: classify by depth
mid=mid.assign(depth=pd.cut(mid.inc_ratio,[-.01,0.05,0.3,0.55],labels=['income ~stopped (<5%)','deep drop (5-30%)','EI-like (30-55%)']))
print("\nby depth of income drop:")
print(mid.groupby('depth',observed=True).agg(n=('L','size'),spend_ratio=('out_ratio','median'),overdraft_share=('neg',lambda x:(x>0).mean())).round(3))
# category-level cut in middle events, shock months vs that account's normal
sm=ms[ms.inshock].merge(mid[['acct']].assign(keep=1).reset_index(),left_on=['account_id','eid'],right_on=['acct','eid'])
print("\nwhich spending fell (shock-month total / normal total), middle events:")
for c in ['household_bills','insurance','loan_payments','cash_withdrawals_genuine','card_withdrawals','transfers_out_other']:
    print(f"  {c:26s} {sm[c].sum()/sm['med_'+c].sum():.2f}")
# recovery: income back to >=80% of I within 3 months after
ms['recov']=ms.money_in>=0.8*ms.med_money_in
r=[]
for e,row in mid.iterrows():
    sub=ms[(ms.account_id==row.acct)&(ms.pos>row.pos1)&(ms.pos<=row.pos1+3)]
    r.append(sub.recov.any())
print("\nincome recovered to >=80% of normal within 3 months after:",round(np.mean(r),3))
mid.to_csv('mid_events.csv')
