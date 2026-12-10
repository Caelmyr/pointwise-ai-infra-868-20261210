"""Pair listening scores, issue review certificates and register actual use."""
from .clips.service import parse_sheet, reviewable_by_sector, score, source_with_clips
from .config import fields
from .pairing.service import score_segments
from .records.contracts import identity
from .records.service import ListeningArchive
from .treatments import service as treatments
from .verdicts import service as verdicts
from .workbench.contracts import Operation

DEMO_TITLE = "林缘声学复听评估台"
PORT = 18595
reorder = True


class Application:
    name = "calltrace"
    operations = (
        Operation("manifest", "POST", "生成待应用处理器的已许可作业清单"),
        Operation("source", "GET", "按记录器回看原始评分"),
        Operation("diff", "GET", "查看评估册之间的得分和配对变更"),
        Operation("scope", "GET", "查看证书的片段许可范围"),
        Operation("proof", "GET", "核对历史证书依据的评估册"),
        Operation("handover", "GET", "生成实际归档任务的处理依据"),
        Operation("load", "POST", "登记旧版和候选版的片段评分"),
        Operation("witness", "POST", "登记换卡区域可信见证册并复验可行关联"),
        Operation("evaluate", "GET", "核对配对和改善率"),
        Operation("evidence", "GET", "查验配对的原始片段和得分"),
        Operation("inventory", "GET", "查看两侧得分及分域覆盖"),
        Operation("certify", "POST", "形成一份降噪采纳决定"),
        Operation("certificate", "GET", "回查决定和范围"),
        Operation("apply", "POST", "按证书登记一段采用任务"),
        Operation("audit", "GET", "回读采用任务与授权"),
        Operation("usage", "GET", "查询实际登记任务的分域分布"),
    )

    def __init__(self, state):
        self.state = state

    def run(self, name, payload):
        mutation = {"load": verdicts.load, "witness": verdicts.register_witness,
                    "certify": verdicts.certify, "apply": treatments.apply}
        with ListeningArchive(self.state) as ledger:
            if name in mutation:
                with ledger.write():
                    return mutation[name](ledger, payload)
            if name == "certificate":
                return ledger.certificate(identity(fields(payload, ("certificate",))["certificate"], "certificate"))
            if name == "manifest":
                return treatments.archive_manifest(ledger, payload)
            if name == "source":
                fields(payload, ("trial", "source"))
                source = identity(payload["source"], "source")
                sheet = parse_sheet(ledger.trial(identity(payload["trial"], "trial"))["sheet"])
                return {"rows": source_with_clips(sheet, source), "source": source}
            if name == "diff":
                fields(payload, ("before", "after"))
                return verdicts.compare_trials(ledger, payload["before"], payload["after"])
            if name == "scope":
                return treatments.review_scope(ledger, fields(payload, ("certificate",))["certificate"])
            if name == "proof":
                return verdicts.certificate_audit(ledger, fields(payload, ("certificate",))["certificate"])
            if name == "handover":
                return treatments.handover(ledger, fields(payload, ("job",))["job"])
            if name == "audit":
                return treatments.audit(ledger, fields(payload, ("job",))["job"])
            if name == "usage":
                return treatments.usage(ledger, payload)
            trial = fields(payload, ("trial",))["trial"]
            if name == "evaluate":
                return verdicts.evaluate(ledger, trial)
            if name == "evidence":
                return verdicts.evidence(ledger, trial)
            if name == "inventory":
                stored = ledger.trial(identity(trial, "trial"))
                return {**stored["inventory"], "by_sector": reviewable_by_sector(parse_sheet(stored["sheet"]))}
        raise ValueError(f"unknown operation {name}")


def row(clip, link, sector, stage, value, listener="listen-a", source="rec-b"):
    return {"clip": clip, "link": link, "sector": sector, "stage": stage, "value": value,
            "listener": listener, "source": source}


def example(trial="clear", ambiguous=False):
    source = []
    for sector, label, old, new in (("pond", "p1", 3, 5), ("pond", "p2", 5, 7),
                                     ("shelf", "s1", 2, 4), ("shelf", "s2", 8, 10)):
        physical = "swap" if ambiguous and sector == "shelf" else label
        source.append(row(f"old-{label}", physical, sector, "before", old, "listen-old", "rec-1"))
        source.append(row(f"new-{label}", physical, sector, "after", new, "listen-new", "rec-2"))
    return {"trial": trial, "processor": "quiet-v2", "rows": source}


def demo(app):
    app.run("load", example())
    applied = app.run("certify", {"certificate": "clear-approval", "trial": "clear", "rule": {"minimum_pairs": 2, "threshold": "7/8"}})
    registered = app.run("apply", {"job": "pond-job", "certificate": "clear-approval", "clip": "old-p1", "sector": "pond", "processor": "quiet-v2"})
    return {"certificate": applied, "job": registered}


def build_inputs(size, rng):
    for index in range(size):
        unit, side = divmod(index, 2)
        current = "after" if side else "before"
        sector_name = "pond" if unit % 2 else "shelf"
        yield score(row(f"c{index}", f"k{unit}", sector_name, current, rng.randint(0, 10)))


def engine(segments):
    return score_segments(segments)
