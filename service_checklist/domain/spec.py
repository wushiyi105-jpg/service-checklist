"""Rules, enums and labels for the service-checklist domain."""
from __future__ import annotations

from typing import Any

STATUSES = ("ready", "needs_docs", "needs_prereq", "not_eligible")
STATUS_LABELS = {
    "ready": "可直接办理",
    "needs_docs": "需补材料",
    "needs_prereq": "需先办前置事项",
    "not_eligible": "不适用本事项",
}
CATEGORIES = ("residence", "social", "business")
DOC_LEVELS = ("required", "conditional")
DOC_STATES = ("ready", "gap", "waived", "na")
DOC_STATE_LABELS = {"ready": "已具备", "gap": "待补", "waived": "可免交", "na": "不适用"}
CHANNELS = ("online", "window", "both")
CHANNEL_LABELS = {"online": "全程网办", "window": "需到窗口", "both": "线上预约＋窗口核验"}

RULE_VERSION = "SVC-RULE-2026.1"
REPORT_PREFIX = "SVC-"
SCHEMA_VERSION = "0.3"
MAX_SOURCES = 6

# 业务常数：全部按天/月显式写出，便于复算
PHOTO_VALID_DAYS = 30
RESIDENCE_REQUIRED_MONTHS = 12
SOCIAL_REQUIRED_MONTHS = 12
LEASE_MIN_MONTHS = 6
DAYS_PER_MONTH = 30
CERT_DAYS = 10
POST_DAYS = 3
MINOR_AGE = 16

# 文本长度约束
GUIDE_MIN, GUIDE_MAX = 40, 140
HOWTO_MIN, HOWTO_MAX = 24, 110
RISK_MIN, RISK_MAX = 12, 90
SUMMARY_MIN, SUMMARY_MAX = 120, 400
RISK_COUNT = (2, 4)

# 九条规则：命中后决定结论或改变路径
RULES: tuple[dict[str, str], ...] = (
    {"code": "R-HUK-01", "name": "户籍适用", "effect": "本地户籍不适用居住证申领"},
    {"code": "R-AGE-01", "name": "年龄适用", "effect": "未满 16 周岁须由监护人代办"},
    {"code": "R-RES-01", "name": "居住登记", "effect": "居住登记须满 12 个月"},
    {"code": "R-SOC-01", "name": "社保缴纳", "effect": "近 12 个月须连续缴纳社保"},
    {"code": "R-REPEAT-01", "name": "重复申领", "effect": "已持有效证件不得重复申领"},
    {"code": "R-DOC-01", "name": "住所证明", "effect": "租赁合同剩余租期须满 6 个月"},
    {"code": "R-PHOTO-01", "name": "相片回执", "effect": "数码相片回执须在 30 天内"},
    {"code": "R-CHANNEL-01", "name": "办理渠道", "effect": "人像采集须到窗口，其余可网办"},
    {"code": "R-FEE-01", "name": "收费标准", "effect": "首次申领免收工本费"},
)

CHECK_LABELS: dict[str, str] = {
    "G1-1": "材料总数与程序一致",
    "G1-2": "待补材料数与程序一致",
    "G1-3": "办理步骤数与程序一致",
    "G1-4": "前置等待天数与程序一致",
    "G1-5": "预计取证日期与程序一致",
    "G2-1": "步骤覆盖且不重复",
    "G2-2": "步骤顺序与程序一致",
    "G2-3": "渠道取值合法",
    "G2-4": "步骤编号合法",
    "G3-1": "覆盖全部待补材料",
    "G3-2": "不写不适用材料",
    "G3-3": "材料获取渠道含动作词",
    "G3-4": "材料说明长度合规",
    "G4-1": "每个步骤都有指引",
    "G4-2": "指引长度合规",
    "G4-3": "指引动作与数字合规",
    "G5-1": "风险条数合规",
    "G5-2": "风险等级合法",
    "G5-3": "风险长度合规",
    "G5-4": "前置未满足必须提示",
    "G6-1": "摘要长度合规",
    "G6-2": "摘要含锚点且无禁用词",
    "G7-1": "八节齐全有序",
    "G7-2": "材料表与步骤表行数正确",
}

REPORT_SECTIONS = (
    "一、办理结论",
    "二、事项与申请人基线",
    "三、一次性材料清单",
    "四、办理路径",
    "五、缺口与补件",
    "六、时限与费用",
    "七、风险提示",
    "八、规则与门禁",
)

ACTION_WORDS = ("预约", "提交", "核验", "采集", "缴费", "领取", "邮寄", "登录", "上传", "补交", "办理")
DOC_CHANNEL_WORDS = ("公安", "政务", "窗口", "粤省事", "i深圳", "自助机", "照相馆", "物业", "单位", "社保", "医院", "民政")
BANNED_TERMS = ("保证办成", "一定通过", "百分百成功", "包过", "绝对没问题", "立等可取")
FABRICATION_TERMS = ("内部渠道", "找关系", "打点", "加急费")

DOC_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "doc_id": "D-01",
        "name": "居民身份证",
        "level": "required",
        "condition": None,
        "source": "申请人自备",
    },
    {
        "doc_id": "D-02",
        "name": "数码相片回执",
        "level": "required",
        "condition": "photo_receipt_days",
        "source": "联网照相馆出具",
    },
    {
        "doc_id": "D-03",
        "name": "居住登记记录",
        "level": "required",
        "condition": "residence_registered_months",
        "source": "公安居住登记系统调取",
    },
    {
        "doc_id": "D-04",
        "name": "社保缴费记录",
        "level": "required",
        "condition": "social_security_months",
        "source": "社保系统核验免交",
    },
    {
        "doc_id": "D-05",
        "name": "房屋租赁合同",
        "level": "conditional",
        "condition": "has_rent_contract",
        "source": "申请人自备（剩余租期满 6 个月）",
    },
    {
        "doc_id": "D-06",
        "name": "结婚证",
        "level": "conditional",
        "condition": "married",
        "source": "民政部门核发",
    },
    {
        "doc_id": "D-07",
        "name": "监护人身份证明",
        "level": "conditional",
        "condition": "is_minor",
        "source": "申请人监护人自备",
    },
    {
        "doc_id": "D-08",
        "name": "授权委托书",
        "level": "conditional",
        "condition": "proxy",
        "source": "申请人签署",
    },
)

STEP_TEMPLATES: tuple[dict[str, Any], ...] = (
    {"step_id": "S-01", "name": "线上预约", "channel": "online", "owner": "申请人", "offset_days": 0, "duration_days": 0},
    {"step_id": "S-02", "name": "窗口提交材料", "channel": "window", "owner": "户政窗口", "offset_days": 1, "duration_days": 1},
    {"step_id": "S-03", "name": "人像采集", "channel": "window", "owner": "户政窗口", "offset_days": 1, "duration_days": 0},
    {"step_id": "S-04", "name": "缴纳工本费", "channel": "both", "owner": "财政非税窗口", "offset_days": 1, "duration_days": 0},
    {"step_id": "S-05", "name": "审核制证", "channel": "online", "owner": "制证中心", "offset_days": CERT_DAYS + 1, "duration_days": CERT_DAYS},
    {"step_id": "S-06", "name": "领取证件", "channel": "both", "owner": "受理窗口或邮政", "offset_days": CERT_DAYS + 1 + POST_DAYS, "duration_days": POST_DAYS},
)


def sort_docs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """gap 优先，其次 ready，再 waived，最后 na；同状态按编号升序。"""
    order = {"gap": 0, "ready": 1, "waived": 2, "na": 3}
    return sorted(rows, key=lambda row: (order.get(row["state"], 9), row["doc_id"]))
