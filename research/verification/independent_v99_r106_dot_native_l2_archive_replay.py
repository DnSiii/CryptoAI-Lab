"""Independent single native L2 archive replay diagnostic; source-only.

No fills, no fee tier, no trading or PnL. Record timestamps and book structure,
never infer missing exchange sequence IDs/checksums from monotonic archive time.
"""
import bisect,hashlib,json,sys,tarfile
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
START=int(datetime(2021,12,9,tzinfo=timezone.utc).timestamp()*1000)
END=int(datetime(2023,10,1,tzinfo=timezone.utc).timestamp()*1000)
def fmt(ms):return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat()
def distinct(p):
    result={}
    for k,v in p:
        if k in result:raise ValueError("duplicate JSON key")
        result[k]=v
    return result
class Side:
    def __init__(self,sign):
        self.sign=sign;self.keys=[];self.vol={}
        self.unknown_dels=0;self.trimmed=0
    def apply(self,levels,snapshot):
        if snapshot:self.keys=[];self.vol={}
        seen=set()
        for lvl in levels:
            if not isinstance(lvl,list) or len(lvl)<2:raise ValueError("bad level structure")
            p,q=map(Decimal,[str(lvl[0]),str(lvl[1])])
            if not p.is_finite() or not q.is_finite() or p<=0 or q<0 or p in seen:raise ValueError("invalid depth level")
            seen.add(p);key=p*self.sign
            if q==0:
                if snapshot:raise ValueError("zero snapshot level")
                if key not in self.vol:self.unknown_dels+=1;continue
                self.keys.remove(key);del self.vol[key]
            else:
                if key not in self.vol:bisect.insort(self.keys,key)
                self.vol[key]=q
        while len(self.keys)>400:
            self.trimmed+=1;del self.vol[self.keys.pop()]
    def top(self):
        return None if not self.keys else (self.keys[0]*self.sign,self.vol[self.keys[0]])
def main(source,out):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    r=json.loads((source/"native_l2_payload_receipt.json").read_bytes())
    assert r["status"]=="DATA_ONLY_ONE_NATIVE_L2_ORIGINAL_PAYLOAD_OBSERVED" and r["economic_trials"]==0
    item=r["selected"];archive=source/item["filename"]
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=r["archive_sha256"]:raise ValueError("archive raw hash mismatch")
    bid=Side(-1);ask=Side(1)
    counts=Counter();fields=Counter();shapes=Counter();member_hash=hashlib.sha256()
    last=None;first=None;maxgap=0;day_mismatch=0;regressions=0;duplicates=0;crosses=0;empty=0;first_cross=None
    maxdepth=[0,0];maxsnapshotdepth=[0,0];firsttop=None;lasttop=None;snapshot_times=[];total=0;nbytes=0
    with tarfile.open(archive,mode="r:gz") as tar:
        members=tar.getmembers();assert len(members)==1 and members[0].isfile()
        info=members[0];assert info.name==r["members"][0]["name"] and info.size==r["members"][0]["uncompressed_bytes"]
        with tar.extractfile(info) as f:
            for line in f:
                member_hash.update(line);nbytes+=len(line)
                obj=json.loads(line,object_pairs_hook=distinct)
                if obj.get("instId")!=item["asset"]:raise ValueError("foreign instrument")
                if str(obj["ts"]).isdecimal() and len(str(obj["ts"]))==13:ts=int(obj["ts"])
                else:raise ValueError("expected Unix-ms timestamp")
                if ts<START or ts>=END:raise ValueError("sealed boundary")
                if fmt(ts)[:10]!=item["date_utc"]:day_mismatch+=1
                if first is None:first=ts
                if last is not None:
                    if ts<last:regressions+=1
                    if ts==last:duplicates+=1
                    maxgap=max(maxgap,ts-last)
                last=ts;action=obj["action"];counts[action]+=1;total+=1
                fields[",".join(sorted(obj))]+=1
                if action not in ("snapshot","update"):raise ValueError("unknown action")
                if counts["snapshot"]==0:raise ValueError("update before first original snapshot")
                snapshot=action=="snapshot"
                if snapshot:snapshot_times.append(ts)
                for label,levels in (("bid",obj["bids"]),("ask",obj["asks"])):
                    if not isinstance(levels,list):raise ValueError("invalid side levels")
                    for lvl in levels:shapes[f"{label}:{len(lvl)}"]+=1
                if snapshot:
                    maxsnapshotdepth=[max(maxsnapshotdepth[0],len(obj["bids"])),max(maxsnapshotdepth[1],len(obj["asks"]))]
                    if max(len(obj["bids"]),len(obj["asks"]))>400:raise ValueError("snapshot exceeds 400 declared levels")
                bid.apply(obj["bids"],snapshot);ask.apply(obj["asks"],snapshot)
                maxdepth=[max(maxdepth[0],len(bid.keys)),max(maxdepth[1],len(ask.keys))]
                b,a=bid.top(),ask.top()
                if b is None or a is None:empty+=1;continue
                if b[0]>=a[0]:
                    crosses+=1
                    if first_cross is None:first_cross=fmt(ts)
                top={"ts_utc":fmt(ts),"best_bid_price":str(b[0]),"best_ask_price":str(a[0]),"best_bid_size":str(b[1]),"best_ask_size":str(a[1])}
                if firsttop is None:firsttop=top
                lasttop=top
    assert nbytes==r["members"][0]["uncompressed_bytes"] and total>0
    payload=dict(status="DATA_ONLY_NATIVE_L2_ARCHIVE_REPLAY_DIAGNOSTIC",archive_sha256=r["archive_sha256"],member_sha256=member_hash.hexdigest(),
        member_bytes=nbytes,instrument=item["asset"],day_utc=item["date_utc"],records=total,actions=dict(counts),record_field_sets=dict(fields),level_shapes=dict(shapes),
        first_record_utc=fmt(first),last_record_utc=fmt(last),declared_day_mismatches=day_mismatch,timestamp_regressions=regressions,equal_timestamp_adjacent_records=duplicates,maximum_observed_timestamp_gap_ms=maxgap,
        snapshot_timestamps_utc=[fmt(t) for t in snapshot_times],max_snapshot_levels_bid_ask=maxsnapshotdepth,max_reconstructed_levels_bid_ask=maxdepth,
        unknown_level_deletions_bid_ask=[bid.unknown_dels,ask.unknown_dels],depth_trim_counts_bid_ask=[bid.trimmed,ask.trimmed],
        reconstructed_crossed_or_locked_records=crosses,first_cross_utc=first_cross,empty_side_records=empty,
        first_top_quote=firsttop,last_top_quote=lasttop,
        source_sequence_ids_present=any("seqId" in k for k in fields),source_checksum_present=any("checksum" in k for k in fields),
        exchange_sequence_continuity_proven=False,executable_fill_proven=False,full_train_l2_complete=False,native_fee_tier_proven=False,
        simulation_of_fills=False,economic_trials=0,validation_opened=False,holdout_accessed=False,orders_enabled=False,promotion_authorized=False)
    (out/"independent_native_l2_replay_diagnostic.json").write_text(json.dumps(payload,indent=2,sort_keys=True)+"\n")
    print(json.dumps(payload,sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
