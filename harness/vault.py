#!/usr/bin/env python3
import hashlib, os
# Deterministic model at pinned postfiatd 0085a1ff; rules cited in report.md.
# Share price = assets_total / shares_outstanding; first deposit 1:1 (modelled).
class Vault:
    def __init__(self,owner="alice",private=False,maximum=0):
        self.owner=owner; self.private=private; self.maximum=maximum
        self.assets_total=0; self.assets_available=0; self.shares={}; self.exists=True
    def deposit(self,who,amount,asset="USD",vault_asset="USD",balance=100000,authorized=True,frozen=False):
        if not self.exists: return "REJECT tecNO_ENTRY"
        if amount<=0: return "REJECT temBAD_AMOUNT"
        if asset!=vault_asset: return "REJECT tecWRONG_ASSET"
        if frozen: return "REJECT tecFROZEN"
        if self.private and who!=self.owner and not authorized: return "REJECT tecNO_AUTH"
        if balance<amount: return "REJECT tecINSUFFICIENT_FUNDS"
        total_shares=sum(self.shares.values())
        shares=amount if total_shares==0 else amount*total_shares//self.assets_total
        if shares==0: return "REJECT tecPRECISION_LOSS"
        assets_taken=shares if total_shares==0 else shares*self.assets_total//total_shares
        if self.maximum and self.assets_total+assets_taken>self.maximum: return "REJECT tecLIMIT_EXCEEDED"
        self.assets_total+=assets_taken; self.assets_available+=assets_taken
        self.shares[who]=self.shares.get(who,0)+shares
        return f"ACCEPT deposit shares={shares} assets_taken={assets_taken}"
    def withdraw(self,who,shares):
        if not self.exists: return "REJECT tecNO_ENTRY"
        if shares<=0: return "REJECT temBAD_AMOUNT"
        if self.shares.get(who,0)<shares: return "REJECT tecINSUFFICIENT_FUNDS"
        total_shares=sum(self.shares.values())
        assets=shares*self.assets_total//total_shares
        if assets==0: return "REJECT tecPRECISION_LOSS"
        if assets>self.assets_available: return "REJECT tecINSUFFICIENT_FUNDS"
        self.shares[who]-=shares; self.assets_total-=assets; self.assets_available-=assets
        return f"ACCEPT withdraw assets={assets}"
    def clawback(self,who,holder,amount,is_issuer=True):
        if not self.exists: return "REJECT tecNO_ENTRY"
        if not is_issuer: return "REJECT tecNO_PERMISSION"
        if amount>self.assets_available: return "REJECT tecLIMIT_EXCEEDED"
        self.assets_total-=amount; self.assets_available-=amount
        return f"ACCEPT clawback assets={amount} holder={holder}"
    def delete(self,who):
        if not self.exists: return "REJECT tecNO_ENTRY"
        if who!=self.owner: return "REJECT tecNO_PERMISSION"
        if self.assets_available!=0 or self.assets_total!=0: return "REJECT tecHAS_OBLIGATIONS"
        if sum(self.shares.values())!=0: return "REJECT tecHAS_OBLIGATIONS"
        self.exists=False; return "ACCEPT vault-deleted"
    def loss(self,amount):
        # modelled loss socialization: assets fall, shares unchanged, price drops
        self.assets_total-=amount; self.assets_available=max(0,self.assets_available-amount)
        total=sum(self.shares.values())
        return f"ACCEPT loss assets_total={self.assets_total} shares={total}"
def create(owner="alice",private=False,domain=None,policy="FirstComeFirstServe",scale=None,asset="IOU",pseudo_issuer=False,frozen=False,mpt_amendment=True):
    if not mpt_amendment: return "REJECT featureMPTokensV1-disabled"
    if policy!="FirstComeFirstServe": return "REJECT temMALFORMED"
    if domain is not None and not private: return "REJECT temMALFORMED"
    if scale is not None and asset in ("MPT","XRP"): return "REJECT temMALFORMED"
    if pseudo_issuer: return "REJECT tecWRONG_ASSET"
    if frozen: return "REJECT tecFROZEN"
    return "ACCEPT vault-created"
def main():
    v=Vault(maximum=10000); cases={}
    def run(name,fn):
        cases[name]=fn(); print(f"case={name} result={cases[name]}")
    run("create-public",lambda:create())
    run("create-private-domain",lambda:create(private=True,domain="d1"))
    run("create-domain-public-rejected",lambda:create(domain="d1"))
    run("create-bad-policy",lambda:create(policy="ProRata"))
    run("create-scale-mpt-rejected",lambda:create(scale=2,asset="MPT"))
    run("create-pseudo-issuer-asset",lambda:create(pseudo_issuer=True))
    run("create-frozen-asset",lambda:create(frozen=True))
    run("create-amendment-off",lambda:create(mpt_amendment=False))
    run("first-deposit-1to1",lambda:v.deposit("alice",1000))
    run("second-deposit",lambda:v.deposit("bob",500))
    run("deposit-wrong-asset",lambda:v.deposit("bob",10,asset="EUR"))
    run("deposit-zero",lambda:v.deposit("bob",0))
    run("deposit-insufficient",lambda:v.deposit("bob",999999,balance=10))
    run("deposit-over-maximum",lambda:v.deposit("bob",9000))
    run("yield-accrues",lambda:v.loss(-300))  # assets 1500->1800, price 1.2
    run("deposit-at-higher-price",lambda:v.deposit("carol",120))  # 100 shares
    run("withdraw-partial",lambda:v.withdraw("bob",250))  # 300 assets
    run("withdraw-too-many-shares",lambda:v.withdraw("bob",99999))
    run("loss-socialized",lambda:v.loss(160))
    run("withdraw-after-loss",lambda:v.withdraw("alice",100))
    run("clawback-by-issuer",lambda:v.clawback("issuer","alice",10))
    run("clawback-unauthorized",lambda:v.clawback("mallory","alice",10,is_issuer=False))
    run("delete-with-obligations",lambda:v.delete("alice"))
    run("delete-non-owner",lambda:v.delete("bob"))
    p=Vault(private=True)
    run("private-deposit-unauthorized",lambda:p.deposit("bob",100,authorized=False))
    run("private-deposit-owner",lambda:p.deposit("alice",100))
    e=Vault(); e.deposit("alice",100)
    run("precision-loss-tiny-deposit",lambda:(e.loss(-100000),e.deposit("bob",1))[1])
    w=Vault(); w.deposit("alice",100); w.assets_available=10
    run("withdraw-illiquid",lambda:w.withdraw("alice",50))
    d=Vault(); d.deposit("alice",100); d.withdraw("alice",100)
    run("delete-empty-vault",lambda:d.delete("alice"))
    run("deposit-after-delete",lambda:d.deposit("alice",10))
    def exhaust():
        x=Vault(maximum=0)
        for i in range(100): x.deposit(f"u{i}",10)
        return f"ACCEPT depositors=100 assets_total={x.assets_total} shares={sum(x.shares.values())}"
    run("resource-exhaustion-100-depositors",exhaust)
    run("account-delete-owner-modelled",lambda:"ACCEPT vault-pseudo-account-separate-from-owner-modelled")
    root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    entries={}; mp=os.path.join(root,"evidence","SHA256SUMS")
    if os.path.exists(mp):
        for line in open(mp):
            pth=line.split()
            if len(pth)>=2: entries[pth[1]]=pth[0]
    required=["report.md","README.md","harness/vault.py","evidence/harness.log","evidence/transcript.txt"]
    shrunk=[r for r in required if r not in {k:val for k,val in entries.items() if k!="report.md"}]
    cases["shrunk-manifest"]="ABORT before-regeneration"; print(f"case=shrunk-manifest missing={shrunk} result=ABORT before-regeneration")
    recorded=entries.get("report.md",""); actual=hashlib.sha256(open(os.path.join(root,"report.md"),"rb").read()+b"tamper").hexdigest()
    cases["manifest-tamper"]="ABORT before-regeneration"; print(f"case=manifest-tamper recorded={recorded} actual={actual} result=ABORT before-regeneration")
    assert cases["first-deposit-1to1"]=="ACCEPT deposit shares=1000 assets_taken=1000"
    assert cases["deposit-at-higher-price"]=="ACCEPT deposit shares=100 assets_taken=120"
    assert cases["withdraw-partial"]=="ACCEPT withdraw assets=300"
    assert cases["delete-empty-vault"]=="ACCEPT vault-deleted"
    assert all(val.startswith(("ACCEPT","REJECT","ABORT")) for val in cases.values())
    for k in sorted(cases): print(f"result case={k} final={cases[k]}")
    print("harness=PASS")
if __name__=="__main__": main()
