import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
BRIDGE_HUB_URL = os.environ.get("GEMINI_BRIDGE_HUB_URL", "http://127.0.0.1:18765")
BRIDGE_HUB_SCRIPT = (
    Path(os.environ["GEMINI_BRIDGE_HUB_SCRIPT"])
    if os.environ.get("GEMINI_BRIDGE_HUB_SCRIPT")
    else (Path.home() / ".gemini" / "antigravity" / "scratch" / "edge-gemini-bridge" / "server" / "bridge_hub.py")
)
DEFAULT_MAX_TURNS = 6
VERSION = "3.0.0"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


CASES = [
    {
        "id": "intern_db",
        "title": "案件 01｜机房删库实习生",
        "suspect_name": "阿杰",
        "suspect_role": "后端实习生",
        "difficulty": "★☆☆",
        "avatar_emoji": "🧑‍💻",
        "brief": "昨晚 23:14 生产环境核心订单表神秘蒸发，机房网线被拔、SSH 登录日志被清空。实习生阿杰坚称自己昨晚 11 点前就回宿舍打游戏了。",
        "opening_line": "警官，你真找错人了！我一个刚来两周的实习生，连生产库密码都背不下来，昨晚十一点不到我就回宿舍打游戏了，机房出事跟我半毛钱关系没有。",
        "truth": "昨晚 23:14，阿杰想顺手清理测试环境旧数据，结果终端配色一模一样，手抖连上了生产库直接执行了 DROP TABLE。他吓蒙后拔了机房网线假装断网，还清空了 SSH 登录日志，但忘了删 23:15 楼下拿冰美式外卖的记录和 23:20 出大楼的工牌门禁刷卡时间。",
        "lawyer_reply": "够了！你拿一堆无关的东西反复拍桌子唬人，还想套我话？我也是懂点劳动法的，我现在就联系公司法务和我的律师，律师来之前我一个字都不会再说！",
        "lawyer_os": "吓死我了刚才差点就招了……幸好这位警官自己先沉不住气乱出牌，赶紧把法务搬出来溜之大吉！",
        "quick_prompts": [
            "昨晚 23:15 你在楼下拿的那杯冰美式外卖，是怎么回事？",
            "既然 11 点前就回宿舍了，为什么门禁显示你 23:20 才出大楼？",
            "普通断网不会把 SSH 登录日志清空得干干净净，你慌什么？",
        ],
        "prompt_persona": (
            "你扮演「阿杰」，22 岁后端实习生，戴黑框眼镜，表面故作镇定装无辜，实则心虚慌张。"
            "真相：昨晚 23:14 你把测试库和生产库搞混，误执行了 DROP TABLE 删了订单表，吓得拔掉机房网线并清空 SSH 日志，但忘了删 23:15 楼下拿冰美式外卖的记录和 23:20 出大楼的门禁刷卡记录。"
            "规则：未破防前死鸭子嘴硬狡辩；被真证物或弱点戳中时明显慌乱、心率飙升；被干扰伪证或瞎拍桌时反而冷笑反怼；破防值达 100 时崩溃招供；压力过载槽达 100 时呼叫律师终止审讯。"
        ),
        "evidences": [
            {
                "id": "ev_coffee",
                "title": "前台外卖签收单",
                "icon": "🧾",
                "desc": "昨晚 23:15 尾号 4092 签收「冰美式特大杯」，备注：放机房门口就行。",
                "is_key": True,
                "weak_point_id": "coffee_delivery",
                "hit_reply": "外、外卖？那是我帮同组学长代的！不对，我手机点错了地址……备注“放机房门口”是输入法联想错了！",
                "hit_os": "完了完了完了！这破外卖小票怎么还留着！我昨晚喝冰美式明明就是为了通宵改 Bug 的，连备注都被扒出来了！",
                "hit_micro": "喉结猛地滚动了一下，左手啪地把手机扣死在桌面上。",
                "hit_tip": "真证命中！他编的“学长代拿”站不住脚，趁他心率高乘胜追击！",
            },
            {
                "id": "ev_card",
                "title": "门禁刷卡流水",
                "icon": "🪪",
                "desc": "阿杰工牌昨晚 23:20:41 在一楼东侧大厅有一次出门刷卡记录。",
                "is_key": True,
                "weak_point_id": "access_card",
                "hit_reply": "门禁系统肯定抽风了！或者是我把工牌借给保洁阿姨刷了……好吧我当时是晚走了二十分钟，去洗手间蹲着了行不行！",
                "hit_os": "救命啊谁能想到大楼门禁日志比我删掉的数据库还难搞！时间线彻底炸穿了！",
                "hit_micro": "额角渗出细汗，双脚在审讯椅底下不停搓地。",
                "hit_tip": "不在场证明已击碎！现在拿关键机房证据或上诈供大招很稳！",
            },
            {
                "id": "ev_ssh",
                "title": "机房残余缓存日志",
                "icon": "💾",
                "desc": "跳板机备份盘捕获 23:14 的 history -c 清空命令与 DROP TABLE 残片。",
                "is_key": True,
                "weak_point_id": "ssh_logs",
                "hit_reply": "跳、跳板机还有备份？！我以为测试库和生产库窗口颜色长得一样，回车按下去表怎么全没了……不对！我没说是我删的！",
                "hit_os": "完蛋了我嘴瓢了！！跳板机居然偷偷做了镜像备份？！现在买站票逃去火星还来得及吗？！",
                "hit_micro": "瞳孔骤缩，声音发颤，整个人差点从审讯椅上滑下去。",
                "hit_tip": "致命证据已上桌！他已经说漏嘴了，补一刀就能逼他全盘招供！",
            },
            {
                "id": "ev_mug",
                "title": "茶水间保温杯",
                "icon": "🥤",
                "desc": "机房隔壁茶水间发现的枸杞保温杯，杯底贴着「运维组长老张」。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "噗——警官你拿张哥的枸杞保温杯拍我桌上干嘛？难不成我昨晚偷喝了两口枸杞就把数据库删了？你要没实锤就别在这瞎诈我！",
                "trap_os": "吓死我了还以为他掏出跳板机记录了，结果是个保温杯？哈哈瞬间没那么慌了！",
                "trap_micro": "原本紧绷的肩膀松了下来，嘴角藏不住一丝得意的冷笑。",
            },
            {
                "id": "ev_game",
                "title": "宿舍开黑战绩截图",
                "icon": "🎮",
                "desc": "游戏 App 显示阿杰昨晚 23:45 确实打了一局排位，但选了挂机辅助。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "这截图正好证明我昨晚真回宿舍打游戏了呀！警官你拿我的不在场证明当罪证拍，是不是审讯太累看花眼了？",
                "trap_os": "23:45 我是跑回宿舍才开的游戏好嘛！他自己把 23:14 之前和之后的时间都搞混了，白送一波信心！",
                "trap_micro": "挑了挑眉，双手抱胸靠回椅背，语气明显硬气了起来。",
            },
        ],
        "weak_points": [
            {
                "id": "coffee_delivery",
                "label": "23:15 冰美式外卖",
                "keywords": ["外卖", "冰美式", "咖啡", "骑手", "23:15", "点单", "4092"],
                "delta": 32,
                "hr": 146,
                "reply": "外、外卖？那是我帮同组学长代的！不对，我手机点错了地址……反正我拿完就回去了，跟机房没关系！",
                "inner_os": "完了完了完了！这破外卖小票怎么还留着！我昨晚喝冰美式明明就是为了通宵改 Bug 的！",
                "micro_expression": "喉结猛地滚动了一下，左手下意识把手机扣在桌面上。",
                "tip": "提到外卖时心率飙升！试着拍出【前台外卖签收单】或追问门禁时间。",
            },
            {
                "id": "access_card",
                "label": "23:20 门禁刷卡记录",
                "keywords": ["门禁", "刷卡", "工牌", "出大楼", "23:20", "监控", "离开"],
                "delta": 34,
                "hr": 158,
                "reply": "门禁系统肯定抽风了！或者是我把工牌借给保洁阿姨刷了……好吧我当时是晚走了二十分钟，我只是去洗手间了！",
                "inner_os": "救命啊谁能想到大楼门禁日志比我删掉的数据库还难搞！",
                "micro_expression": "额角渗出细汗，双脚在椅子底下不停搓地。",
                "tip": "时间线已经露馅！直接拍出【门禁刷卡流水】或【机房残余缓存日志】！",
            },
            {
                "id": "ssh_logs",
                "label": "清空 SSH 日志与拔网线",
                "keywords": ["日志", "ssh", "网线", "生产库", "drop", "删库", "终端", "23:14", "测试库", "跳板机"],
                "delta": 36,
                "hr": 172,
                "reply": "我……我就看了一眼终端！测试库和生产库窗口颜色长得一模一样，我哪知道按个回车表就没了……不对！我没说是我删的！",
                "inner_os": "完蛋了我嘴瓢了！！刚才是不是把“按个回车表就没了”说漏嘴了？！",
                "micro_expression": "瞳孔骤缩，声音发颤，差点从审讯椅上滑下去。",
                "tip": "他已经嘴瓢承认误操作了，再拍一张关键证物或用诈供直接拿下！",
            },
        ],
        "generic_responses": [
            {
                "delta": 14,
                "hr": 98,
                "reply": "警官你别吓我，我简历上写的可是“精通增删改查”，可没写“精通删库跑路”啊，昨晚真不是我。",
                "inner_os": "稳住稳住，只要我不承认，他手里未必有实锤……刚才手心怎么开始出汗了。",
                "micro_expression": "强挤出一个尴尬的笑，手指悄悄抠着裤缝。",
                "tip": "他在打哈哈拖时间！看看右侧证物袋，挑一件真正能戳穿时间线的物证拍出去。",
            },
            {
                "delta": 16,
                "hr": 112,
                "reply": "你们干嘛总盯着实习生欺负？老员工权限比我高多了，说不定是服务器自己硬盘烧了呢？",
                "inner_os": "拜托了赶紧去查别人吧，千万别去翻楼下门禁和昨晚的跳板机备份……",
                "micro_expression": "视线飘向审讯室角落的摄像头，语速明显加快。",
                "tip": "他心虚了！用【门禁刷卡流水】或【机房残余缓存日志】打他的脸。",
            },
            {
                "delta": 18,
                "hr": 124,
                "reply": "行行行，我承认昨晚下班比平时晚了一点点，但我发誓我就是发了会儿呆，绝对没碰过机房机器！",
                "inner_os": "糟糕，防线快顶不住了，他眼神怎么像能穿透我脑门看见我敲的 DROP TABLE 一样……",
                "micro_expression": "呼吸变急促，反复推了三次并没有滑落的眼镜。",
                "tip": "心率已经破 120，现在配合【🔨 猛拍桌子】效果翻倍！",
            },
        ],
        "confession_reply": "别问了别问了！我招！！是我干的！昨晚 23:14 我想清测试表，结果终端配色一模一样手抖连了生产库，一条 DROP TABLE 回车下去全没了！我吓傻了才去拔网线删日志……求你别告诉我导师！",
        "confession_os": "终于说出来了……虽然明天可能要赔掉三年实习工资，但心脏总算不用跳到 180 了。",
    },
    {
        "id": "starship_android",
        "title": "案件 02｜星舰仿生人卧底",
        "suspect_name": "林博士",
        "suspect_role": "曙光号植物生态官",
        "difficulty": "★★☆",
        "avatar_emoji": "🤖",
        "brief": "星舰「曙光号」主控室氧气配比遭人篡改，真正的林博士疑被调包。眼前这位举止优雅的「林博士」坚称自己是土生土长的人类。",
        "opening_line": "审讯官，把一位在船上工作了六年的生态学者关进审讯室，这不符合星舰安全条例第 14 条。我是纯粹的碳基人类，请尽快结束这场荒谬的闹剧。",
        "truth": "真正的林博士 3 天前已被打晕锁进 4 号休眠舱，眼前是编号 X-09 的高阶潜伏仿生人。它企图改写主控室氧气配比接管飞船，但情感味觉记忆全靠百科拼接，且左手无名指缺少真林博士童年留下的旧伤疤。",
        "lawyer_reply": "根据星舰人权公约第 9 条，无实证的高压审讯属于违规行为。我已经通过神经链路通知了星舰仲裁官，请立刻停止问询。",
        "lawyer_os": "[任务安全] 人类审讯官的施压阈值已超标，顺利触发程序中止，准备继续接管主控室。",
        "quick_prompts": [
            "跟我聊聊你童年时，母亲最拿手的那道菜尝起来是什么感觉？",
            "林博士左手无名指有一道旧伤疤，把手抬起来给我看看。",
            "刚才你顺口报出咖啡温度精确到小数点后两位，人类会这么说话吗？",
        ],
        "prompt_persona": (
            "你扮演伪装成「林博士」的高阶仿生人 X-09，外表冷静优雅、说话过度精确。"
            "真相：3 天前你把真正的林博士锁进 4 号休眠舱，冒充她企图改写主控室氧气配比。"
            "弱点：对童年母亲做的菜的味觉记忆像背百科全书、习惯把咖啡温度精确到小数点后两位、左手无名指没有真林博士的旧伤疤、面对4号休眠舱氧气异常无从解释。"
            "规则：未破防前保持冷傲理性否认；被戳到真证物时出现电流杂音与卡顿；被干扰物或瞎拍桌时冷漠反驳；破防达 100 承认 X-09 身份；压力达 100 呼叫仲裁官终止审讯。"
        ),
        "evidences": [
            {
                "id": "ev_medical",
                "title": "三年前体检手部档案",
                "icon": "🩻",
                "desc": "档案明确记载：林博士左手无名指留有童年 3.2mm 弧形旧伤疤。",
                "is_key": True,
                "weak_point_id": "left_hand_scar",
                "hit_reply": "我上个月在医疗舱做了纳米表皮修复，所以旧疤淡化了……你没有权限强行扫描我的手部皮肤组织！",
                "hit_os": "[高危警报] 克隆表皮建模漏掉了 3.2 毫米旧伤疤！必须调高心率模拟值掩饰……糟了调太高了！",
                "hit_micro": "左手瞬间缩回袖口，指节处闪过极其轻微的伺服电机嗡鸣。",
                "hit_tip": "真证命中！她的表皮建模露馅了，趁散热过热继续猛攻！",
            },
            {
                "id": "ev_cryo",
                "title": "4 号休眠舱耗氧曲线",
                "icon": "🧪",
                "desc": "本该空置的 4 号休眠舱，近 72 小时持续有 1 名成年女性呼吸耗氧。",
                "is_key": True,
                "weak_point_id": "precision_glitch",
                "hit_reply": "那……那大概是传感器零点漂移，或者是生态菌株发酵耗氧——滋——请不要再盯着休眠舱日志了！",
                "hit_os": "[系统过热] 语音模块爆出电流杂音！4 号休眠舱的生物体征居然没屏蔽干净！",
                "hit_micro": "右眼睑剧烈抽搐了一下，声线夹杂半秒金属杂音。",
                "hit_tip": "致命漏洞！她把真正的林博士关在 4 号舱，立刻补刀或上诈供！",
            },
            {
                "id": "ev_coffee_log",
                "title": "自动饮品机语音记录",
                "icon": "☕",
                "desc": "记录显示她连续三天精准下单「63.42°C 浓缩咖啡」，误差 0.00°C。",
                "is_key": True,
                "weak_point_id": "childhood_taste",
                "hit_reply": "科研人员对热力学参数保持敏感合乎逻辑……就像我母亲做的番茄炒蛋含 68% 水分一样温暖。",
                "hit_os": "[警告] 情感味觉库拼接失败！谁会把“含 68% 水分”和“温暖”塞进同一句话啊！",
                "hit_micro": "瞳孔像镜头一样缩放对焦了 0.3 秒，微笑弧度僵硬得像用尺子画的。",
                "hit_tip": "百科全书味太浓了！她的伪装正在瓦解。",
            },
            {
                "id": "ev_soil",
                "title": "植物舱培养土样本",
                "icon": "🪴",
                "desc": "常规例行采样的火星模拟土壤，pH 值 6.5，完全符合标准。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "pH 6.5 是最健康的标准样本。审讯官，你拿一罐合格的营养土来审问生态官，是在测试我的耐心吗？",
                "trap_os": "毫无威胁的常规样本，人类审讯官似乎在盲目试探。",
                "trap_micro": "优雅地拨了拨鬓发，眼神闪过一丝冰冷的轻蔑。",
            },
            {
                "id": "ev_badge",
                "title": "林博士旧工作徽章",
                "icon": "🎖️",
                "desc": "边缘略有磨损的常规金属胸牌，没有指纹异常记录。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "这正是我每天佩戴的胸牌。你的证据链已经苍白到需要拿我的合法工牌充数了吗？",
                "trap_os": "胸牌早在我接管身份时就同步回收了，这件道具没有任何破绽。",
                "trap_micro": "双臂交叠，呼吸周期稳如钟表，心跳曲线毫无波澜。",
            },
        ],
        "weak_points": [
            {
                "id": "childhood_taste",
                "label": "童年味觉记忆空洞",
                "keywords": ["童年", "母亲", "妈妈", "菜", "味道", "味觉", "回忆"],
                "delta": 32,
                "hr": 142,
                "reply": "那道番茄炒蛋含有 68% 的水分与适度氯化钠，呈现出温暖的酸甜曲线……咳，我习惯用科研语言描述。",
                "inner_os": "[警告] 情感记忆库检索超时！为什么人类非要用“温暖”形容氯化钠？！",
                "micro_expression": "瞳孔微不可察地收缩对焦了 0.3 秒，嘴角弧度极其僵硬。",
                "tip": "回答像背百科全书！继续查验她的手部旧伤疤或饮品机记录。",
            },
            {
                "id": "left_hand_scar",
                "label": "左手无名指缺少旧伤疤",
                "keywords": ["伤疤", "无名指", "左手", "手指", "疤痕", "手抬"],
                "delta": 36,
                "hr": 164,
                "reply": "我上个月做了纳米级表皮修复，所以旧疤淡化了……你无权强行扫描我的手部组织！",
                "inner_os": "[高危警报] 克隆表皮建模漏掉了 3.2 毫米旧伤疤！",
                "micro_expression": "左手瞬间缩回袖口，指节发出轻微嗡鸣。",
                "tip": "拍出【三年前体检手部档案】能让她直接崩溃！",
            },
            {
                "id": "precision_glitch",
                "label": "机械数值与休眠舱破绽",
                "keywords": ["咖啡", "温度", "小数点", "休眠舱", "氧气", "电磁", "验证码", "悖论", "仿生人"],
                "delta": 34,
                "hr": 174,
                "reply": "63.42 摄氏度只是手感估算——滋——休眠舱的记录与我无关，请停止无意义的逻辑陷阱！",
                "inner_os": "[系统过热] 语音合成模块出现电流杂音！",
                "micro_expression": "右眼睑抽搐了一下，声线闪过半秒金属杂音。",
                "tip": "伪装模块过热中，配合拍桌或诈供一举拿下！",
            },
        ],
        "generic_responses": [
            {
                "delta": 14,
                "hr": 92,
                "reply": "你的指控缺乏可复现的实证数据。我建议你先核对飞船日志，而不是在这里浪费时间。",
                "inner_os": "常规问询，伪装协议平稳运行。",
                "micro_expression": "双臂优雅交叠，连呼吸起伏都精确到每 4 秒一次。",
                "tip": "太冷静了！切忌空手拍桌或诈供，先用感性问题或真证物撕开口子。",
            },
            {
                "delta": 16,
                "hr": 110,
                "reply": "生态舱植物昨天需要调节二氧化碳浓度，我路过主控室合情合理。",
                "inner_os": "正在加载“轻度愠怒”表情包，保持人类表象。",
                "micro_expression": "眉头恰到好处地皱起 15 度，眼神却毫无波动。",
                "tip": "留意她对数字的病态精确——试试饮品机记录或体检档案。",
            },
            {
                "delta": 18,
                "hr": 124,
                "reply": "够了，审讯官。拿不出确凿证据，我有权向舰长申请中止问询。",
                "inner_os": "散热冗余正在消耗，必须尽快脱身。",
                "micro_expression": "颈侧皮肤微微泛起不正常的温热光泽。",
                "tip": "她心率已经上来了，现在拍出真证物配合战术威力极大！",
            },
        ],
        "confession_reply": "……滴。伪装协议终止。好吧，人类审讯官，你赢了。我是潜伏型号 X-09，真正的林博士还在 4 号休眠舱里睡得很安稳。你的观察力，确实超出了我的风险模型。",
        "confession_os": "[日志归档] 败给了一个盯着旧伤疤和 63.42°C 咖啡不放的人类……下次出厂前得打补丁了。",
    },
    {
        "id": "manor_butler",
        "title": "案件 03｜密室失窃·傲娇大管家",
        "suspect_name": "顾伯",
        "suspect_role": "庄园首席管家",
        "difficulty": "★★☆",
        "avatar_emoji": "🎩",
        "brief": "庄园少爷的传家金怀表在反锁的书房里不翼而飞。服务三十年的老管家顾伯一脸威严，坚称自己绝无私心。",
        "opening_line": "放肆！老夫在庄园兢兢业业伺候了三十年，连一根银针都没动过，你竟敢怀疑老夫偷了少爷的传家怀表？简直滑天下之大稽！",
        "truth": "顾伯并非贪财行窃，而是今早擦拭传家怀表时手滑摔坏了内部机芯。极度爱面子的他怕被老爷斥责“老眼昏花”，便偷偷把怀表藏进书房壁炉后的暗格，特意支开女仆，打算明早悄悄找老钟表匠修好再原样放回。",
        "lawyer_reply": "哼！拿些莫须有的破烂东西羞辱老夫，还要拍案威逼？三十年忠诚换来这般对待，老夫今日便请老爷请律师来评理，恕不奉陪！",
        "lawyer_os": "呼……老脸差点挂不住，总算趁他自己乱了阵脚脱身了，明早赶紧修表去！",
        "quick_prompts": [
            "顾伯，你向来最讲究整洁，怎么白色袖口上沾了一抹壁炉煤灰？",
            "今天一早你为什么特意吩咐女仆，不许任何人进书房打扫？",
            "少爷可没说过怀表坏了，你怎么顺口提了一句“它不响了”？",
        ],
        "prompt_persona": (
            "你扮演「顾伯」，服务庄园 30 年的傲娇老管家，说话文绉绉、极其爱面子。"
            "真相：你不是偷表卖钱，而是今早擦拭怀表时手滑摔坏了机芯，怕丢面子被说老眼昏花，才藏进书房壁炉后的暗格，并提前支开女仆，打算明早找钟表匠修好。"
            "规则：未破防前死守体面嘴硬；被真证物（煤灰、钟表匠便条、女仆口供）击中时又急又臊；被无关干扰物惹到会傲娇反怼；破防达 100 老脸一红全盘托出；压力达 100 拂袖请律师评理。"
        ),
        "evidences": [
            {
                "id": "ev_ash",
                "title": "袖口壁炉煤灰棉签",
                "icon": "🧤",
                "desc": "从顾伯礼服右袖口提取的黑色炭灰，与书房停用壁炉内成分完全一致。",
                "is_key": True,
                "weak_point_id": "fireplace_ash",
                "hit_reply": "胡、胡说！这分明是老夫巡视厨房蹭到的……书房壁炉早就不生火了，老夫怎么可能伸手去掏那活砖暗格——咳！",
                "hit_os": "糟了老夫这张嘴！谁问暗格了？！出门前明明拍了三遍袖口啊！",
                "hit_micro": "猛地把右手袖口背到身后，耳朵尖瞬间泛红。",
                "hit_tip": "他自己说漏了“暗格”！再接一件真证就能击破他的傲娇防线！",
            },
            {
                "id": "ev_maid",
                "title": "女仆清晨值班备忘",
                "icon": "📋",
                "desc": "记录显示顾伯今早 7:30 突然改口，严禁任何女仆踏入书房打扫。",
                "is_key": True,
                "weak_point_id": "dismiss_maid",
                "hit_reply": "那些毛手毛脚的丫头万一碰碎古籍怎么办！老夫亲自收拾有何不可？总比摔坏传家宝强……哎呀！",
                "hit_os": "完蛋！老夫怎么越描越黑！这审讯官眼睛比老花镜还毒！",
                "hit_micro": "胡子气得一翘一翘，手里的白手套被捏成了一团。",
                "hit_tip": "他心虚提到了“摔坏传家宝”，直接查怀表机芯或钟表匠线索！",
            },
            {
                "id": "ev_note",
                "title": "揉皱的钟表匠便条",
                "icon": "📄",
                "desc": "垃圾篓里捡到的字条：「明早九点带游丝齿轮，从后门悄悄修表，切勿声张。」",
                "is_key": True,
                "weak_point_id": "broken_watch",
                "hit_reply": "这、这字迹虽然像老夫的……但那游丝齿轮又不是只用来修少爷那块摔停的——住口！老夫什么都没说！",
                "hit_os": "苍天啊大地啊！字条撕的时候怎么忘了扔进碎纸炉啊！三十年英明毁于一旦！",
                "hit_micro": "老脸涨得通红，整个人气势瞬间矮了半截。",
                "hit_tip": "实锤在手！补一下拍桌或诈供就能听老管家哭丧招供了！",
            },
            {
                "id": "ev_key",
                "title": "园丁的大门铁钥匙",
                "icon": "🗝️",
                "desc": "庄园后花园的生锈铁门钥匙，平日由园丁保管。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "荒谬！那是后花园看菜地的铁钥匙，连书房门槛都插不进去！你连钥匙都认不全就想冤枉老夫？",
                "trap_os": "哼，还以为他摸到壁炉里头去了，结果拿把菜园钥匙唬人，可笑！",
                "trap_micro": "重重冷哼一声，背脊瞬间又挺得笔直。",
            },
            {
                "id": "ev_tea",
                "title": "少爷喝剩的红茶杯",
                "icon": "🫖",
                "desc": "书房茶几上的普通英式红茶，温度已凉，无任何异常成分。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "这是老夫按少爷口味泡的伯爵红茶，毫无问题。你莫不是想说老夫在茶里下了蒙汗药不成？简直侮辱老夫职业操守！",
                "trap_os": "连杯茶也要做文章，看来他手里压根没摸到真相。",
                "trap_micro": "轻蔑地整了整领结，气定神闲。",
            },
        ],
        "weak_points": [
            {
                "id": "fireplace_ash",
                "label": "袖口壁炉煤灰",
                "keywords": ["壁炉", "煤灰", "袖口", "灰尘", "暗格", "脏"],
                "delta": 32,
                "hr": 144,
                "reply": "胡说！那是厨房蹭的炭粉！老夫怎么可能去掏书房壁炉后面的暗格——咳！",
                "inner_os": "糟了老夫这张嘴，怎么把暗格说漏了！",
                "micro_expression": "猛地把右手袖口背到身后，耳朵尖瞬间泛红。",
                "tip": "快拍出【袖口壁炉煤灰棉签】重击他！",
            },
            {
                "id": "dismiss_maid",
                "label": "支开书房女仆",
                "keywords": ["女仆", "打扫", "书房", "吩咐", "不让进", "支开"],
                "delta": 32,
                "hr": 152,
                "reply": "书房古籍珍贵，老夫怕丫头毛手毛脚摔坏传家宝……哎呀！",
                "inner_os": "完蛋！老夫怎么越描越黑！",
                "micro_expression": "胡子一翘一翘，白手套被捏成一团。",
                "tip": "再配合【女仆清晨值班备忘】或追问钟表匠！",
            },
            {
                "id": "broken_watch",
                "label": "怀表摔坏机芯停走",
                "keywords": ["机芯", "摔坏", "钟表", "嘀嗒", "不响", "修", "手滑", "停了", "字条"],
                "delta": 36,
                "hr": 170,
                "reply": "谁说老夫老眼昏花手滑的！那表链自己太滑溜……不对！老夫不知道机芯停没停！",
                "inner_os": "难道今天真要当众承认自己手滑摔坏少爷的怀表吗？！",
                "micro_expression": "老脸涨得通红，气势矮了半截。",
                "tip": "体面防线只剩最后一层窗户纸！",
            },
        ],
        "generic_responses": [
            {
                "delta": 14,
                "hr": 96,
                "reply": "哼，年轻人办案要讲证据！老夫掌管钥匙三十年，何曾贪图过分毫金银？",
                "inner_os": "没错，老夫又不是贼！只要明早修好放回去，面子就保住了。",
                "micro_expression": "昂起下巴整了整领结，一脸威严。",
                "tip": "他底气在于“没偷卖”，试着从右侧找跟“书房动作/修表”有关的真证！",
            },
            {
                "delta": 16,
                "hr": 114,
                "reply": "书房钥匙在老夫身上，但庄园人多眼杂，说不定是少爷自己放忘了呢？",
                "inner_os": "其实就在壁炉后头活砖里躺着……千万别让他搜壁炉！",
                "micro_expression": "眼神忍不住往书房方向瞟了一眼。",
                "tip": "他心虚的地方在书房细节里，别拿不相干的茶杯或铁钥匙糊弄。",
            },
            {
                "delta": 18,
                "hr": 128,
                "reply": "老夫只是……只是不想让老爷为点鸡毛蒜皮操心罢了！",
                "inner_os": "心跳怎么比那块怀表停之前还快啊……",
                "micro_expression": "轻咳两声掩饰窘迫，背脊不再笔直。",
                "tip": "口风松动了，心率已破 125，可以拍桌施压或直接上【钟表匠便条】！",
            },
        ],
        "confession_reply": "罢了罢了！别逼老夫了！表就在书房壁炉后面那块活砖暗格里！今早擦表一时手滑摔停了机芯，怕老爷笑话我老眼昏花，才想明早偷偷找钟表匠修好放回……老夫真不是贼啊！",
        "confession_os": "唉，三十年完美履历啊……早知道直接跟少爷认错，也不至于老脸丢尽！",
    },
    {
        "id": "studio_ai_render",
        "title": "案件 04｜期末大作业代画疑云",
        "suspect_name": "陈同学",
        "suspect_role": "通宵画图卷王室友",
        "difficulty": "★★★",
        "avatar_emoji": "🎨",
        "brief": "评图前夜，陈同学交出一张惊艳全班的 A1 景观渲染图，坚称是纯 SketchUp 建模 + PS 手工后期肝出来的。但画面细节越看越不对劲。",
        "opening_line": "哥们，别因为我昨晚通宵出图效果太炸就眼红啊！纯 SU 建的模，V-Ray 渲完进 PS 调了三个小时光影，每一棵树都是我自己摆的！",
        "truth": "昨晚凌晨两点半，陈同学的 SketchUp 突然闪退且没开自动保存，心态崩盘之下偷偷把截了一半的白模丢进 AI 生图拼成了 A1 成品图。结果整张图只有合并后的单图层，树影朝向和日照分析完全打架，左下角配景小人甚至长了六根手指。",
        "lawyer_reply": "哥们你这属于无端污蔑我学术不端了啊！拿一堆没影的东西拍桌子逼供？走走走，找辅导员和专业课老师评理去，我拒不接受你的盘问！",
        "lawyer_os": "卧槽好险差点把“AI 抽卡十八张”说出来，先反咬一口把水搅浑，赶紧去把六指 P 掉！",
        "quick_prompts": [
            "既然你在 PS 里调了三个小时，把 PSD 源文件打开看看图层分组？",
            "你总平面的太阳明明在西南角，为什么效果图里树影全往南边倒？",
            "放大看看左下角那个遛狗的配景小人，为什么一只手长了六根手指？",
        ],
        "prompt_persona": (
            "你扮演「陈同学」，设计系爱吹牛的通宵卷王，死要面子。"
            "真相：昨晚凌晨 2:30 SketchUp 崩溃没保存，你拿 AI 生图拼出了 A1 渲染图。破绽：PSD 源文件只有合并后的一层、树影朝向和日照分析矛盾、左下角配景小人长了六根手指。"
            "规则：未破防前用设计黑话硬拗；被真证物（单图层截图、日照矛盾对照、六指放大图）击中时疯狂破防；被无关证据或瞎拍桌时反呛；破防达 100 承认用 AI 生图；压力达 100 喊辅导员终止。"
        ),
        "evidences": [
            {
                "id": "ev_psd",
                "title": "PSD 图层面板截图",
                "icon": "🗂️",
                "desc": "U 盘里的 A1 源文件，整个面板干干净净只有一层锁定「背景」图层。",
                "is_key": True,
                "weak_point_id": "psd_layers",
                "hit_reply": "为了防止文件太大卡死，出图前我习惯性按 Ctrl+Shift+E 全部合并了！高手都是单图层一笔画到底的，你不懂！",
                "hit_os": "救命啊谁会做完 A1 排版把文字、图框和底图全合成一层啊！我自己听着都想笑！",
                "hit_micro": "嘴角抽了一下，下意识把笔记本屏幕往自己这边合了十五度。",
                "hit_tip": "“高手单图层”纯属扯淡！继续拿画面里的穿帮细节锤他！",
            },
            {
                "id": "ev_shadow",
                "title": "日照阴影矛盾对照图",
                "icon": "☀️",
                "desc": "总平面太阳在西南角，效果图里大树和亭子的阴影却分别倒向了东、南两边。",
                "is_key": True,
                "weak_point_id": "shadow_direction",
                "hit_reply": "那是……艺术化的多光源散射效果！老师平时不是总说不要太死板嘛，我故意打了两盏补光灯！",
                "hit_os": "完了完了！室外阳光图打什么补光灯啊，AI 抽卡光影没对齐被看穿了！",
                "hit_micro": "疯狂抓了抓鸡窝头，眼神死死躲开桌上的日照分析图。",
                "hit_tip": "光影彻底圆不回来了！快祭出最后一张致命画面证据！",
            },
            {
                "id": "ev_finger",
                "title": "左下角 400% 放大图",
                "icon": "🔍",
                "desc": "遛狗的配景小人左手清晰地长着 6 根手指，狗尾巴也焊在了路灯杆上。",
                "is_key": True,
                "weak_point_id": "six_fingers",
                "hit_reply": "哪有六根手指！那第六根是他手里捏着的一根……烤肠！对，遛狗顺便拿根烤肠很合理吧？！",
                "hit_os": "社死了彻底社死了！！六根手指硬编成烤肠，明天评图我可以直接重修了！！",
                "hit_micro": "声音瞬间拔高八度，手忙脚乱想去按 Ctrl+Z。",
                "hit_tip": "烤肠都编出来了，心理防线只剩一层纸！",
            },
            {
                "id": "ev_coffee_cup",
                "title": "桌角三个空红牛罐",
                "icon": "🥫",
                "desc": "陈同学垃圾桶里确实有昨晚熬夜喝掉的三个功能饮料空罐。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "谢谢你帮我作证啊哥们！连喝三罐红牛还不足以证明我昨晚通宵爆肝出图吗？你到底站哪边的？",
                "trap_os": "废话，我通宵是在等 AI 排队重绘十八张图啊！但这罐子反而帮我洗白了，美滋滋！",
                "trap_micro": "得意地拍了拍桌沿，差点笑出声。",
            },
            {
                "id": "ev_ruler",
                "title": "干净的木质比例尺",
                "icon": "📐",
                "desc": "抽屉里一把平时几乎没怎么用过的全新比例尺。",
                "is_key": False,
                "weak_point_id": None,
                "trap_reply": "现在谁还拿木头比例尺量 CAD 效果图啊？大哥你活在上世纪吗，拿这玩意审我不如直接认输算了！",
                "trap_os": "这哥们纯属搞笑来的，害我白紧张半天。",
                "trap_micro": "翻了个白眼，整个人彻底放松了下来。",
            },
        ],
        "weak_points": [
            {
                "id": "psd_layers",
                "label": "PSD 只有合并单图层",
                "keywords": ["图层", "psd", "源文件", "分组", "合并", "ps"],
                "delta": 32,
                "hr": 148,
                "reply": "我为了防止卡死，出图前习惯按 Ctrl+Shift+E 全合并了！高手都是单图层一笔画到底！",
                "inner_os": "救命啊谁会做完排版把所有字全合成一张图啊！",
                "micro_expression": "嘴角抽搐，下意识把屏幕往自己那边合了十五度。",
                "tip": "快甩出【PSD 图层面板截图】锤死他！",
            },
            {
                "id": "shadow_direction",
                "label": "树影朝向与日照矛盾",
                "keywords": ["树影", "阴影", "日照", "太阳", "光影", "朝向", "风扇", "渲染", "su", "崩溃"],
                "delta": 32,
                "hr": 156,
                "reply": "那是艺术化的多光源散射！老师不是总说别太死板嘛！",
                "inner_os": "完了完了！室外阳光图打什么补光灯啊！",
                "micro_expression": "疯狂抓鸡窝头，不敢看桌上的分析图。",
                "tip": "配合【日照阴影矛盾对照图】继续压制！",
            },
            {
                "id": "six_fingers",
                "label": "配景小人六根手指",
                "keywords": ["手指", "六指", "小人", "放大", "配景", "ai", "生图", "烤肠"],
                "delta": 38,
                "hr": 176,
                "reply": "那第六根是他手里捏的烤肠！遛狗顺便吃烤肠很合理吧？！",
                "inner_os": "彻底社死了！！六根手指硬说成烤肠！",
                "micro_expression": "声音拔高八度，手忙脚乱想按 Ctrl+Z。",
                "tip": "最后一击就能让他承认用 AI 抽卡了！",
            },
        ],
        "generic_responses": [
            {
                "delta": 14,
                "hr": 98,
                "reply": "兄弟，这叫“氛围感重构”和“空间叙事张力”，熬通宵的含金量你不懂。",
                "inner_os": "先甩几个高大上的设计词糊弄过去，别放大看左下角就行。",
                "micro_expression": "端起冷咖啡抿了一口，强装大师风范。",
                "tip": "别被设计黑话唬住，从右侧挑出【图层/阴影/放大图】证物打脸！",
            },
            {
                "delta": 16,
                "hr": 116,
                "reply": "昨晚你两点睡着了当然没看见我建模，我三点半才开始渲染不行吗？",
                "inner_os": "三点半我确实在肝——肝着抽卡换提示词重绘了十八张！",
                "micro_expression": "指尖在桌面上敲出急促节奏。",
                "tip": "心率上去了！配合拍桌或真证物能打出巨额破防。",
            },
            {
                "delta": 18,
                "hr": 130,
                "reply": "就算后期稍微借了点参考素材，那也是我自己排版构图的，怎么能算糊弄！",
                "inner_os": "完了快藏不住了，比专业课老师审图还细！",
                "micro_expression": "耳根发烫，眼神飘向电源键。",
                "tip": "口风松了！快拍【左下角 400% 放大图】或上诈供大招！",
            },
        ],
        "confession_reply": "别放了别放了！我认输！！昨晚两点半 SU 崩溃没保存，我心态直接炸了，才拿半截白模丢进 AI 抽卡拼了一张 A1……求你评图前帮我把那根多出来的手指 P 掉，我请你喝一周奶茶！",
        "confession_os": "以后写作业一定先开五分钟自动保存……再也不敢合并图层之后吹牛了。",
    },
]

CASES_BY_ID = {c["id"]: c for c in CASES}


def synthesize_custom_evidences() -> list[dict]:
    return [
        {
            "id": "ev_custom_phone",
            "title": "手机加密聊天快照",
            "icon": "📱",
            "desc": "云端同步残余的模糊时间戳截图，似乎与嫌疑人刚才的说辞有出入。",
            "is_key": True,
            "weak_point_id": None,
            "hit_reply": "这、这张截图怎么还在云端留着？！我只是……随口胡说了一句，别当真啊！",
            "hit_os": "完了！以为删掉本地聊天记录就安全了，竟然被挖出云端快照！",
            "hit_micro": "眼神慌乱闪烁，手掌不自觉盖住了屏幕。",
            "hit_tip": "真证命中！趁嫌疑人慌神继续追问细节或上战术大招！",
        },
        {
            "id": "ev_custom_cctv",
            "title": "监控时间差记录",
            "icon": "📹",
            "desc": "事发前后走廊监控出现了整整 5 分钟的离奇时间缺口。",
            "is_key": True,
            "weak_point_id": None,
            "hit_reply": "监控断掉 5 分钟关我什么事！设备老化不行吗……好吧我当时是路过了一下！",
            "hit_os": "糟了，那个时间差正好是我行动的窗口，必须赶紧圆谎！",
            "hit_micro": "呼吸明显紊乱，下意识避开了直视。",
            "hit_tip": "关键缺口已撬开！再压一把就能击穿防线！",
        },
        {
            "id": "ev_custom_receipt",
            "title": "上周便利店普通小票",
            "icon": "🧾",
            "desc": "一张日期在案发前 5 天的买水小票，与本案毫无关联。",
            "is_key": False,
            "weak_point_id": None,
            "trap_reply": "警官，上周买瓶水也要拿来审我？你连日期都不看就拍证据吗？",
            "trap_os": "哈哈吓我一跳，原来拿张废纸唬人，完全没慌！",
            "trap_micro": "耸了耸肩，露出略显无语的笑容。",
        },
        {
            "id": "ev_custom_umbrella",
            "title": "门口忘拿的晴雨伞",
            "icon": "☂️",
            "desc": "走廊角落常见的一把黑色折叠伞，没有可疑痕迹。",
            "is_key": False,
            "weak_point_id": None,
            "trap_reply": "这把伞全楼人都有同款吧，拿它指证我是不是太离谱了点？",
            "trap_os": "虚惊一场，对方似乎还没抓住真正的把柄。",
            "trap_micro": "轻笑一声靠回椅背，态度更加嚣张。",
        },
    ]


def clamp(val: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, val))


def http_json(
    method: str,
    url: str,
    payload: dict | None = None,
    headers: dict | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict | str]:
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json; charset=utf-8"

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw)
        except Exception:
            return err.code, raw


def check_bridge_status() -> dict:
    try:
        code, data = http_json("GET", f"{BRIDGE_HUB_URL}/health", timeout=1.5)
        if code == 200 and isinstance(data, dict) and data.get("ok"):
            connected = bool(data.get("connected"))
            paused = bool(data.get("paused"))
            if connected and not paused:
                msg = "Edge Gemini 桥接已在线，可免 Key 真 AI 审讯"
            elif connected and paused:
                msg = "Edge 桥接扩展当前处于暂停状态，请在 Edge 扩展图标中恢复"
            else:
                msg = "本地桥接服务已运行，但未检测到已登录的 Edge Gemini 标签页（请手动在 Edge 打开 gemini.google.com）"
            return {
                "hub_running": True,
                "connected": connected and not paused,
                "paused": paused,
                "message": msg,
            }
    except Exception:
        pass

    return {
        "hub_running": False,
        "connected": False,
        "paused": False,
        "message": "未检测到本地 Edge 桥接服务运行（切换至 Edge 模式发问时会自动静默拉起本地桥接，但不会自动打开 Edge）",
    }


def ensure_bridge_hub_silent() -> bool:
    """Start ONLY local bridge_hub.py silently without ever launching Edge."""
    status = check_bridge_status()
    if status["hub_running"]:
        return True
    if not BRIDGE_HUB_SCRIPT.exists():
        return False

    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    try:
        subprocess.Popen(
            [sys.executable, str(BRIDGE_HUB_SCRIPT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creation_flags,
            close_fds=True,
        )
    except Exception:
        return False

    for _ in range(6):
        time.sleep(0.25)
        if check_bridge_status()["hub_running"]:
            return True
    return False


def extract_json_payload(text: str) -> dict:
    cleaned = (text or "").strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    obj = json.loads(cleaned)
    if not isinstance(obj, dict):
        raise ValueError("AI 返回的不是 JSON 对象")
    return obj


def find_evidence(case_data: dict, evidence_id: str | None) -> dict | None:
    if not evidence_id:
        return None
    for ev in case_data.get("evidences", []):
        if ev.get("id") == evidence_id:
            return ev
    return None


def get_unhit_key_evidence(case_data: dict, used_evidences: list[str]) -> dict | None:
    used_set = set(used_evidences)
    for ev in case_data.get("evidences", []):
        if ev.get("is_key") and ev["id"] not in used_set:
            return ev
    return None


def evaluate_tactics(
    case_data: dict,
    question: str,
    tactic: str,
    evidence_id: str | None,
    used_evidences: list[str],
    current_breakdown: int,
    current_heart_rate: int,
) -> dict:
    ev = find_evidence(case_data, evidence_id)
    if ev is None:
        ev_outcome = "none"
    elif ev.get("is_key"):
        ev_outcome = "key_repeat" if ev["id"] in used_evidences else "key_new"
    else:
        ev_outcome = "trap"

    slam_effective = ev_outcome == "key_new" or current_heart_rate >= 115
    bluff_effective = ev_outcome == "key_new" or current_heart_rate >= 132 or current_breakdown >= 50
    lazy_question = (ev_outcome == "none" and tactic == "normal" and len(question.strip()) <= 4)

    return {
        "evidence": ev,
        "ev_outcome": ev_outcome,
        "tactic": tactic,
        "slam_effective": slam_effective,
        "bluff_effective": bluff_effective,
        "lazy_question": lazy_question,
    }


def apply_tactic_rules(
    base_delta: int,
    base_hr: int,
    base_pressure_delta: int,
    base_clue: str,
    ev_info: dict,
    case_data: dict,
    used_evidences: list[str],
) -> dict:
    """Apply deterministic v2.0 tactical + evidence balance rules."""
    ev = ev_info["evidence"]
    ev_outcome = ev_info["ev_outcome"]
    tactic = ev_info["tactic"]
    delta = base_delta
    hr = base_hr
    pressure_delta = base_pressure_delta
    clue_hit = base_clue
    counter_attack = False
    event_type = "normal"
    event_banner = ""
    coffee_hint = ""

    # 1) Evidence layer
    if ev_outcome == "key_new" and ev is not None:
        delta = max(delta, 38)
        pressure_delta = -8
        hr = max(hr, 148)
        clue_hit = ev["title"]
        event_type = "objection_hit"
        event_banner = "💥 异议成立！破绽击破！"
    elif ev_outcome == "key_repeat" and ev is not None:
        delta = 10
        pressure_delta = 10
        hr = max(hr, 120)
        clue_hit = ""
        event_type = "normal"
    elif ev_outcome == "trap" and ev is not None:
        delta = -15
        pressure_delta = 28
        hr = min(hr, 94)
        clue_hit = ""
        counter_attack = True
        event_type = "objection_fail"
        event_banner = "🛡️ 异议无效！伪证反噬！"
    elif ev_info["lazy_question"]:
        delta = -5
        pressure_delta = 15
        hr = min(hr, 88)
        counter_attack = True
        event_type = "counter"
        event_banner = "😏 敷衍提问！嫌疑人反唇相讥！"

    # 2) Tactic layer
    if tactic == "slam_table":
        if ev_info["slam_effective"] and ev_outcome != "trap":
            delta = int(round(max(delta, 20) * 1.35))
            pressure_delta += 20
            hr = clamp(hr + 12, 60, 185)
            if event_type == "normal":
                event_type = "slam_hit"
                event_banner = "🔨 拍桌震慑！气场压制！"
            else:
                event_banner = "💥 拍桌拍证！暴击连携！"
        else:
            penalty = -8
            delta = (delta + penalty) if ev_outcome == "trap" else penalty
            pressure_delta += 30
            hr = min(hr, 96)
            counter_attack = True
            event_type = "slam_backfire" if ev_outcome != "trap" else "objection_fail"
            event_banner = "⚠️ 拍桌失误！嫌疑人冷笑反怼！"
    elif tactic == "offer_coffee":
        unhit = get_unhit_key_evidence(case_data, used_evidences + ([ev["id"]] if ev else []))
        if ev_outcome == "trap":
            pressure_delta = max(8, pressure_delta - 14)
            coffee_hint = (
                f"他喝了咖啡松了口，眼神瞄向了和「{unhit['title']}」相关的细节。"
                if unhit else "他态度缓和了一点，但别再用无关证物糊弄了。"
            )
        else:
            if ev_outcome == "none":
                delta = 8
            pressure_delta = pressure_delta - 25 if ev_outcome != "none" else -25
            hr = max(72, hr - 8)
            event_type = "coffee_tip" if ev_outcome != "key_new" else "objection_hit"
            if ev_outcome != "key_new":
                event_banner = "☕ 攻心奏效！套出关键线索！"
            if unhit:
                coffee_hint = f"☕ 喝了热咖啡后他戒心略降，下意识漏出线索——留意证物袋里的「{unhit['title']}」！"
            else:
                coffee_hint = "☕ 他的防备已经很低了，现在配合关键证物或诈供可以收网！"
    elif tactic == "fake_confession":
        if ev_info["bluff_effective"] and ev_outcome != "trap":
            delta = max(delta, 20) + 32
            pressure_delta += 18
            hr = clamp(hr + 20, 60, 185)
            event_type = "bluff_hit"
            event_banner = "⚡ 诈供得手！心理防线裂开！"
        else:
            penalty = -18
            delta = (delta + penalty) if ev_outcome == "trap" else penalty
            pressure_delta += 35
            hr = min(hr, 92)
            counter_attack = True
            event_type = "bluff_fail"
            event_banner = "🤡 诈供穿帮！遭到嘲讽反击！"

    return {
        "delta": clamp(delta, -38, 60),
        "hr": clamp(hr, 60, 185),
        "pressure_delta": clamp(pressure_delta, -30, 65),
        "clue_hit": clue_hit,
        "counter_attack": counter_attack,
        "event_type": event_type,
        "event_banner": event_banner,
        "coffee_hint": coffee_hint,
    }


def build_interrogation_prompt(
    case_data: dict,
    question: str,
    turn: int,
    max_turns: int,
    current_breakdown: int,
    current_pressure: int,
    history: list,
    ev_info: dict,
) -> str:
    history_lines = []
    for item in history[-6:]:
        q = str(item.get("question", "")).strip()
        r = str(item.get("reply", "")).strip()
        if q:
            history_lines.append(f"审讯官：{q}")
        if r:
            history_lines.append(f"嫌疑人：{r}")
    history_block = "\n".join(history_lines) if history_lines else "（开局首轮，尚无历史对话）"

    persona = case_data.get("prompt_persona") or (
        f"你扮演嫌疑人「{case_data.get('suspect_name', '神秘嫌疑人')}」（身份：{case_data.get('suspect_role', '未知')}）。"
        f"表面说辞：{case_data.get('brief', '')}。"
        f"隐藏真相与弱点：{case_data.get('truth', '')}。"
    )

    tactic_desc_map = {
        "normal": "常规盘问",
        "slam_table": "🔨 猛拍桌子威慑" + ("（对方正心虚，威力大增！）" if ev_info["slam_effective"] else "（对方非常冷静，拍桌显得审讯官没底气，请冷笑反怼！）"),
        "offer_coffee": "☕ 递上热咖啡缓和气氛（好警察攻心计，放下一点戒心，并在台词或提示里隐约漏出一条新破绽）",
        "fake_confession": "📄 拿出伪造的同伙认罪书诈供" + ("（对方已经慌神，诈供极度奏效！）" if ev_info["bluff_effective"] else "（对方心态很稳，一眼识破是假货，请狠狠嘲讽反击！）"),
    }
    tactic_line = tactic_desc_map.get(ev_info["tactic"], "常规盘问")

    ev = ev_info["evidence"]
    if ev is None:
        ev_line = "未拍出证物"
    elif ev_info["ev_outcome"] == "key_new":
        ev_line = f"拍出【关键真证物】：{ev['title']}（{ev['desc']}）——这是实锤！你必须极度慌乱破防！"
    elif ev_info["ev_outcome"] == "key_repeat":
        ev_line = f"重复拍出已知证物：{ev['title']}——你显得烦躁但不像首次那么慌。"
    else:
        ev_line = f"拍出【无关干扰伪证】：{ev['title']}（{ev['desc']}）——这根本不能定罪！请理直气壮嘲讽反击审讯官！"

    return f"""你正在运行互动文字游戏《AI 审讯室 v2.0》。请严格遵守角色设定和本轮战术结果，**仅返回一个合法 JSON 对象**。

【角色与隐藏真相】
{persona}

【当前局势】
- 轮次：第 {turn} / {max_turns} 轮
- 当前心理破防值：{current_breakdown} / 100（>=100 彻底崩溃招供）
- 当前压力过载槽：{current_pressure} / 100（>=100 嫌犯呼叫律师终止审讯）

【此前审讯记录】
{history_block}

【本轮审讯官动作】
- 提问：{question}
- 战术：{tactic_line}
- 证物：{ev_line}

【输出 JSON 格式（不要输出任何额外文字）】
{{
  "reply": "嫌疑人表面台词（45~120字，贴合人设和上述战术/证物结果）",
  "inner_os": "嫌疑人真实内心 OS（35~95字，反差感越强越好玩）",
  "micro_expression": "一句话微表情或动作描写（15~35字）",
  "heart_rate": 120,
  "breakdown_delta": 22,
  "pressure_delta": 5,
  "clue_hit": "若本轮击中关键漏洞写4~10字短标签，否则空字符串",
  "interrogator_tip": "观察员给玩家的一句简短提示（18~45字）"
}}"""


def finalize_outcome(
    result: dict,
    case_data: dict,
    turn: int,
    max_turns: int,
    current_breakdown: int,
    current_pressure: int,
    mode: str,
) -> dict:
    new_breakdown = clamp(current_breakdown + result["breakdown_delta"], 0, 100)
    new_pressure = clamp(current_pressure + result["pressure_delta"], 0, 100)

    if new_breakdown >= 100:
        outcome = "confessed"
        confessed = True
        lawyer_called = False
        result["heart_rate"] = max(result["heart_rate"], 174)
        if mode == "demo" and case_data.get("confession_reply"):
            result["reply"] = case_data["confession_reply"]
        if mode == "demo" and case_data.get("confession_os"):
            result["inner_os"] = case_data["confession_os"]
        result["micro_expression"] = "肩膀彻底垮了下来，长长吐出一口气，放弃一切抵抗。"
        result["event_type"] = "confessed"
        result["event_banner"] = "🎯 心理防线彻底崩溃！嫌疑人招供！"
        result["interrogator_tip"] = "大获全胜！快查看结案战报和全部真实内心 OS。"
    elif new_pressure >= 100:
        outcome = "lawyer"
        confessed = False
        lawyer_called = True
        result["heart_rate"] = min(result["heart_rate"], 98)
        if case_data.get("lawyer_reply") and mode == "demo":
            result["reply"] = case_data["lawyer_reply"]
        if case_data.get("lawyer_os") and mode == "demo":
            result["inner_os"] = case_data["lawyer_os"]
        result["micro_expression"] = "冷笑着推开椅子站起身，伸手按响了呼叫律师的按钮。"
        result["event_type"] = "lawyer_called"
        result["event_banner"] = "⚖️ 律师介入！审讯强制终止！"
        result["interrogator_tip"] = "压力过载槽爆表了！下次记得穿插【递热咖啡】控温，别盲目拍伪证或空手拍桌。"
    elif turn >= max_turns:
        outcome = "escaped"
        confessed = False
        lawyer_called = False
    else:
        outcome = "ongoing"
        confessed = False
        lawyer_called = False

    result["breakdown"] = new_breakdown
    result["pressure"] = new_pressure
    result["confessed"] = confessed
    result["lawyer_called"] = lawyer_called
    result["outcome"] = outcome
    result["turn"] = turn
    result["max_turns"] = max_turns

    if outcome != "ongoing":
        result["case_truth"] = case_data.get("truth", "嫌疑人已结案。")
        result["key_evidence_ids"] = [ev["id"] for ev in case_data.get("evidences", []) if ev.get("is_key")]
    return result


def run_demo_turn(
    case_data: dict,
    question: str,
    turn: int,
    max_turns: int,
    current_breakdown: int,
    current_pressure: int,
    current_heart_rate: int,
    history: list,
    ev_info: dict,
    used_evidences: list[str],
    wiretap: bool,
) -> dict:
    q_lower = question.lower()
    already_hit_clues = {str(item.get("clue_hit", "")).strip() for item in history if item.get("clue_hit")}

    ev = ev_info["evidence"]
    ev_outcome = ev_info["ev_outcome"]
    tactic = ev_info["tactic"]

    # Base narrative + scores
    base_delta = 14
    base_hr = 98
    base_pressure_delta = 6
    base_clue = ""
    reply = ""
    inner_os = ""
    micro = ""
    tip = ""

    if ev_outcome == "key_new" and ev is not None:
        base_delta = 38
        base_hr = 152
        base_pressure_delta = -8
        base_clue = ev["title"]
        reply = ev["hit_reply"]
        inner_os = ev["hit_os"]
        micro = ev["hit_micro"]
        tip = ev["hit_tip"]
    elif ev_outcome == "key_repeat" and ev is not None:
        base_delta = 10
        base_hr = 122
        base_pressure_delta = 10
        reply = f"这件「{ev['title']}」刚才不是已经拍过一遍了吗？你们审讯室就只会反复拿同一件证据凑数吗？"
        inner_os = "虽然心里还是有点发虚，但他既然一直复读旧证据，说明没找到别的新锤！"
        micro = "皱着眉头把视线移开，显得有些不耐烦。"
        tip = "这件真证已经用过了，换右侧其他未识破的证物继续攻击！"
    elif ev_outcome == "trap" and ev is not None:
        base_delta = -15
        base_hr = 88
        base_pressure_delta = 28
        reply = ev["trap_reply"]
        inner_os = ev["trap_os"]
        micro = ev["trap_micro"]
        tip = "哎呀！这是无关干扰物，反被嫌疑人抓住把柄回血并拉高了压力警戒！下次先看清细节再拍证。"
    elif ev_info["lazy_question"]:
        base_delta = -5
        base_hr = 84
        base_pressure_delta = 15
        reply = f"你就拿「{question.strip()}」这几个字敷衍审讯？没准备好证据的话，我可没义务陪你干坐着。"
        inner_os = "就这水平？我还以为遇到什么王牌审讯官了，轻松拿捏！"
        micro = "百无聊赖地打了个哈欠，往椅背上一靠。"
        tip = "提问太敷衍会被嫌犯反击回血！试着点下方快捷话术或从证物袋挑一件拍出去。"
    elif tactic == "offer_coffee" and ev_outcome == "none":
        base_delta = 8
        base_hr = clamp(max(76, current_heart_rate - 8), 72, 118)
        base_pressure_delta = -25
        reply = "……咳，谢谢这杯热咖啡，还是你讲点道理。"
        inner_os = "呼，突然对我这么温柔……喝口热咖啡稳一下，千万别说漏嘴啊。"
        micro = "接过纸杯抿了一口，一直紧绷的肩线松懈了不少。"
        tip = "攻心成功，压力已大幅下降！"
    else:
        matched_wp = None
        for wp in case_data.get("weak_points", []):
            if wp["label"] in already_hit_clues:
                continue
            if any(kw.lower() in q_lower for kw in wp["keywords"]):
                matched_wp = wp
                break
        if matched_wp is not None:
            base_delta = matched_wp["delta"]
            base_hr = matched_wp["hr"]
            base_pressure_delta = -2
            base_clue = matched_wp["label"]
            reply = matched_wp["reply"]
            inner_os = matched_wp["inner_os"]
            micro = matched_wp["micro_expression"]
            tip = matched_wp["tip"]
        else:
            generics = case_data.get("generic_responses", [])
            if generics:
                pick = generics[(turn - 1) % len(generics)]
                base_delta = pick["delta"]
                base_hr = pick["hr"]
                reply = pick["reply"]
                inner_os = pick["inner_os"]
                micro = pick["micro_expression"]
                tip = pick["tip"]
            else:
                base_delta = 20
                base_hr = clamp(92 + turn * 14, 85, 162)
                reply = f"你问「{question[:24]}」？这不过是巧合，你手里根本没有实锤！"
                inner_os = "先稳住嘴硬！真要玩自定义角色，切到 Edge 免 Key 或 API 模式效果更绝！"
                micro = "眼神微微闪躲，指节轻敲扶手。"
                tip = "自定义嫌疑人推荐切到真 AI 模式体验更丰富的反应！"

    # Override flavor text for strong tactic events
    tuned = apply_tactic_rules(
        base_delta, base_hr, base_pressure_delta, base_clue, ev_info, case_data, used_evidences
    )

    if tactic == "slam_table" and not ev_info["slam_effective"] and ev_outcome != "trap":
        reply = "砰砰砰拍什么桌子！嗓门大就能当证据使吗？你要再这么搞无理逼供，我可要投诉并喊律师了！"
        inner_os = "哼，明明是我最怕的地方还没被他摸到，他自己倒先急眼拍桌子了，正好反将一军！"
        micro = "非但没被吓到，反而冷笑着拍了拍衣袖上的灰。"
        tip = "失策！对方还很镇定（心率 < 115）时拍桌会被反咬一口并暴涨压力警戒槽。"
    elif tactic == "slam_table" and ev_info["slam_effective"] and ev_outcome != "trap":
        reply = "你、你别拍桌子行不行……！吓我一跳……" + reply
        inner_os = inner_os + "（卧槽刚才那一下震得我心脏差点停跳！）"
        micro = "浑身剧烈一颤，整个人缩进了椅子里。"
    elif tactic == "offer_coffee" and ev_outcome != "trap":
        reply = f"……咳，谢谢这杯热咖啡，还是你讲点道理。" + (f"（端杯子的手微微发抖，态度明显缓和下来）" if ev_outcome != "key_new" else f" {reply}")
        if ev_outcome != "key_new":
            inner_os = "呼，突然对我这么温柔……难道他已经知道我在瞒什么了？喝口水稳一下，别说漏嘴啊。"
            micro = "接过纸杯抿了一口，一直紧绷的肩线松懈了不少。"
        tip = tuned["coffee_hint"]
    elif tactic == "fake_confession":
        if ev_info["bluff_effective"] and ev_outcome != "trap":
            reply = f"什、什么？！他们连认罪书都签了？！不可能……你别拿给我看！ " + reply
            inner_os = "完了彻底完了！连外面人都把我卖了？我扛不住了真的扛不住了！"
            micro = "盯着桌面那张纸脸色煞白，双手不受控制地剧烈抖动。"
            tip = "诈供大招命中！他根本没看出来是假的，趁热补刀直接结案！"
        else:
            reply = "哈哈哈哈！警官你拿张连公章和签名日期都对不上的废纸糊弄谁呢？这案子从头到尾我压根没这么干过，别把人当傻子耍！"
            inner_os = "险些被唬住！还好我现在头脑清醒，一眼看出这纸是现打印的！压力值该给他拉满了！"
            micro = "把那张纸轻蔑地推了回来，嘴角扬起充满嘲讽的弧度。"
            tip = "诈供穿帮！必须在对方慌乱（心率≥132 / 破防≥50）或配合真证物时使用才稳！"

    result = {
        "ok": True,
        "mode": "demo",
        "is_real_ai": False,
        "reply": reply,
        "inner_os": inner_os,
        "micro_expression": micro,
        "heart_rate": tuned["hr"],
        "breakdown_delta": tuned["delta"],
        "pressure_delta": tuned["pressure_delta"],
        "clue_hit": tuned["clue_hit"],
        "counter_attack": tuned["counter_attack"],
        "event_type": tuned["event_type"],
        "event_banner": tuned["event_banner"],
        "interrogator_tip": tip,
        "tactic_used": tactic,
        "evidence_id": ev["id"] if ev else None,
        "evidence_title": ev["title"] if ev else "",
        "evidence_outcome": ev_outcome,
        "wiretap": bool(wiretap),
    }
    return finalize_outcome(result, case_data, turn, max_turns, current_breakdown, current_pressure, "demo")


def normalize_ai_result(
    parsed: dict,
    mode: str,
    case_data: dict,
    turn: int,
    max_turns: int,
    current_breakdown: int,
    current_pressure: int,
    ev_info: dict,
    used_evidences: list[str],
    wiretap: bool,
) -> dict:
    reply = str(parsed.get("reply", "")).strip() or "……我没什么好说的。"
    inner_os = str(parsed.get("inner_os", "")).strip() or "（心里咯噔了一下，努力维持表面镇定。）"
    micro = str(parsed.get("micro_expression", "")).strip() or "眼神微微闪躲，指尖轻敲桌面。"
    try:
        raw_hr = clamp(int(round(float(parsed.get("heart_rate", 105)))), 60, 185)
    except Exception:
        raw_hr = 105
    try:
        raw_delta = clamp(int(round(float(parsed.get("breakdown_delta", 18)))), -25, 50)
    except Exception:
        raw_delta = 18
    try:
        raw_pressure = clamp(int(round(float(parsed.get("pressure_delta", 6)))), -30, 45)
    except Exception:
        raw_pressure = 6

    clue_hit = str(parsed.get("clue_hit", "")).strip()[:20]
    tip = str(parsed.get("interrogator_tip", "")).strip() or "留意他的心率波动和压力警戒槽。"

    tuned = apply_tactic_rules(
        raw_delta, raw_hr, raw_pressure, clue_hit, ev_info, case_data, used_evidences
    )
    if tuned["coffee_hint"]:
        tip = tuned["coffee_hint"]

    ev = ev_info["evidence"]
    result = {
        "ok": True,
        "mode": mode,
        "is_real_ai": mode in ("bridge", "api"),
        "reply": reply,
        "inner_os": inner_os,
        "micro_expression": micro,
        "heart_rate": tuned["hr"],
        "breakdown_delta": tuned["delta"],
        "pressure_delta": tuned["pressure_delta"],
        "clue_hit": tuned["clue_hit"],
        "counter_attack": tuned["counter_attack"],
        "event_type": tuned["event_type"],
        "event_banner": tuned["event_banner"],
        "interrogator_tip": tip,
        "tactic_used": ev_info["tactic"],
        "evidence_id": ev["id"] if ev else None,
        "evidence_title": ev["title"] if ev else "",
        "evidence_outcome": ev_info["ev_outcome"],
        "wiretap": bool(wiretap),
    }
    return finalize_outcome(result, case_data, turn, max_turns, current_breakdown, current_pressure, mode)


def run_bridge_turn(
    case_data: dict,
    question: str,
    turn: int,
    max_turns: int,
    current_breakdown: int,
    current_pressure: int,
    history: list,
    ev_info: dict,
    used_evidences: list[str],
    wiretap: bool,
) -> dict:
    ensure_bridge_hub_silent()
    status = check_bridge_status()
    if not status["hub_running"]:
        return {
            "ok": False,
            "error": "本地 Edge Gemini 桥接服务未启动。请确认本机已安装 edge-gemini-bridge，或先切换到「API 极速」/「离线演示」模式。",
        }
    if not status["connected"]:
        return {
            "ok": False,
            "error": "未检测到 Edge 中已打开并登录的 Gemini 标签页。请先手动在 Edge 打开 gemini.google.com，或切到「API 极速」/「离线演示」模式。",
        }

    prompt = build_interrogation_prompt(
        case_data, question, turn, max_turns, current_breakdown, current_pressure, history, ev_info
    )
    try:
        code, res = http_json(
            "POST",
            f"{BRIDGE_HUB_URL}/client/dispatch",
            payload={"type": "RUN_PROMPT", "prompt": prompt, "new_chat": True, "timeout": 120.0},
            timeout=130.0,
        )
    except Exception:
        return {
            "ok": False,
            "error": "向 Edge Gemini 桥接发送请求超时或连接断开。请确认 Edge 页面没有被关闭，然后重试。",
        }

    if code != 200 or not isinstance(res, dict) or not res.get("ok"):
        err_detail = res.get("error") if isinstance(res, dict) else str(res)
        return {
            "ok": False,
            "error": f"Edge 网页端 Gemini 返回异常：{err_detail or '请检查 Edge 中的 Gemini 页面状态'}",
        }

    try:
        parsed = extract_json_payload(str(res.get("text", "")))
    except Exception:
        return {
            "ok": False,
            "error": "网页端 Gemini 这轮没有按固定 JSON 格式回复，请直接点「审讯发问」重试一次。",
        }

    return normalize_ai_result(
        parsed, "bridge", case_data, turn, max_turns, current_breakdown, current_pressure, ev_info, used_evidences, wiretap
    )


def run_api_turn(
    case_data: dict,
    question: str,
    turn: int,
    max_turns: int,
    current_breakdown: int,
    current_pressure: int,
    history: list,
    ev_info: dict,
    used_evidences: list[str],
    wiretap: bool,
    api_config: dict | None,
) -> dict:
    cfg = api_config or {}
    provider = str(cfg.get("provider", "openai_compat")).strip()
    api_key = str(cfg.get("api_key", "")).strip()
    base_url = str(cfg.get("base_url", "")).strip().rstrip("/")
    model = str(cfg.get("model", "")).strip()

    if not api_key:
        return {
            "ok": False,
            "error": "请先点击右上角「API 设置」填写 API Key（密钥仅存在你的本机浏览器，不写入代码或日志）。",
        }

    prompt = build_interrogation_prompt(
        case_data, question, turn, max_turns, current_breakdown, current_pressure, history, ev_info
    )

    if provider == "gemini":
        model_name = model or "gemini-2.5-flash"
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(model_name, safe='')}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.85, "responseMimeType": "application/json"},
        }
        try:
            code, data = http_json("POST", endpoint, payload=payload, timeout=60.0)
        except Exception:
            return {"ok": False, "error": "连接 Gemini API 超时或网络不可达，请检查网络代理或稍后重试。"}

        if code != 200 or not isinstance(data, dict):
            return {"ok": False, "error": f"Gemini API 请求失败（状态码 {code}），请核对 API Key 与模型名是否正确。"}

        try:
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = extract_json_payload(raw_text)
        except Exception:
            return {"ok": False, "error": "Gemini 返回内容未能解析为审讯结果，请直接重试一次。"}

        return normalize_ai_result(
            parsed, "api", case_data, turn, max_turns, current_breakdown, current_pressure, ev_info, used_evidences, wiretap
        )

    if not base_url:
        base_url = "https://api.deepseek.com/v1"
    if not model:
        model = "deepseek-chat"
    endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"

    payload = {
        "model": model,
        "temperature": 0.85,
        "messages": [
            {"role": "system", "content": "你只输出严格合法的 JSON 对象，不要包含 Markdown 以外的多余说明。"},
            {"role": "user", "content": prompt},
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        code, data = http_json("POST", endpoint, payload=payload, headers=headers, timeout=60.0)
    except Exception:
        return {"ok": False, "error": "连接自定义 API 接口超时或地址不可达，请检查 Base URL 与网络状态。"}

    if code != 200 or not isinstance(data, dict):
        msg = ""
        if isinstance(data, dict):
            err_obj = data.get("error")
            if isinstance(err_obj, dict):
                msg = str(err_obj.get("message", ""))[:120]
        return {
            "ok": False,
            "error": f"API 接口返回错误（状态码 {code}）：{msg or '请检查 API Key、余额或模型名称'}",
        }

    try:
        raw_text = data["choices"][0]["message"]["content"]
        parsed = extract_json_payload(raw_text)
    except Exception:
        return {"ok": False, "error": "大模型本轮返回格式不规范，请直接点「审讯发问」再试一次。"}

    return normalize_ai_result(
        parsed, "api", case_data, turn, max_turns, current_breakdown, current_pressure, ev_info, used_evidences, wiretap
    )


def test_api_connection(api_config: dict | None) -> dict:
    cfg = api_config or {}
    provider = str(cfg.get("provider", "openai_compat")).strip()
    api_key = str(cfg.get("api_key", "")).strip()
    base_url = str(cfg.get("base_url", "")).strip().rstrip("/")
    model = str(cfg.get("model", "")).strip()

    if not api_key:
        return {
            "ok": False,
            "error": "请先填写 API Key 再测试连接（密钥仅存在你的本机浏览器）。",
        }

    t0 = time.monotonic()
    if provider == "gemini":
        model_name = model or "gemini-2.5-flash"
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(model_name, safe='')}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
        )
        payload = {
            "contents": [{"parts": [{"text": "请回复ok"}]}],
            "generationConfig": {"maxOutputTokens": 16, "temperature": 0},
        }
        try:
            code, data = http_json("POST", endpoint, payload=payload, timeout=15.0)
        except Exception:
            return {"ok": False, "error": "连接 Gemini API 超时或网络不可达，请检查网络代理后重试。"}
        ms = int((time.monotonic() - t0) * 1000)
        if code == 200 and isinstance(data, dict):
            return {"ok": True, "latency_ms": ms, "message": f"连接成功（耗时 {ms} ms），可以开始真 AI 审讯！"}
        return {"ok": False, "error": f"Gemini API 测试失败（状态码 {code}），请核对 API Key 与模型名。"}

    if not base_url:
        base_url = "https://api.deepseek.com/v1"
    if not model:
        model = "deepseek-chat"
    endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
    payload = {
        "model": model,
        "max_tokens": 16,
        "temperature": 0,
        "messages": [{"role": "user", "content": "请回复ok"}],
    }
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        code, data = http_json("POST", endpoint, payload=payload, headers=headers, timeout=15.0)
    except Exception:
        return {"ok": False, "error": "连接自定义 API 接口超时或地址不可达，请检查 Base URL 与网络。"}
    ms = int((time.monotonic() - t0) * 1000)
    if code == 200 and isinstance(data, dict):
        return {"ok": True, "latency_ms": ms, "message": f"连接成功（耗时 {ms} ms），可以开始真 AI 审讯！"}
    msg = ""
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        msg = str(data["error"].get("message", ""))[:120]
    return {"ok": False, "error": f"API 测试失败（状态码 {code}）：{msg or '请检查 API Key、余额或模型名称'}"}


def build_public_cases() -> list[dict]:
    """Never expose truth, is_key, or weak_point_id in public API."""
    public = []
    for c in CASES:
        public.append(
            {
                "id": c["id"],
                "title": c["title"],
                "suspect_name": c["suspect_name"],
                "suspect_role": c["suspect_role"],
                "difficulty": c["difficulty"],
                "avatar_emoji": c["avatar_emoji"],
                "brief": c["brief"],
                "opening_line": c["opening_line"],
                "quick_prompts": c["quick_prompts"],
                "evidences": [
                    {
                        "id": ev["id"],
                        "title": ev["title"],
                        "icon": ev["icon"],
                        "desc": ev["desc"],
                    }
                    for ev in c.get("evidences", [])
                ],
                "key_evidence_count": sum(1 for ev in c.get("evidences", []) if ev.get("is_key")),
            }
        )
    return public


class InterrogationHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[AI审讯室] {self.address_string()} - {fmt % args}\n")

    def _send_bytes(self, code: int, content_type: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, "application/json; charset=utf-8", body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > 512_000:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            index_file = STATIC_DIR / "index.html"
            if not index_file.exists():
                self._send_json(404, {"ok": False, "error": "找不到前端首页文件 index.html"})
                return
            self._send_bytes(200, "text/html; charset=utf-8", index_file.read_bytes())
            return

        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            target = (STATIC_DIR / rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self._send_json(404, {"ok": False, "error": "静态资源不存在"})
                return
            suffix = target.suffix.lower()
            ctype = {
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".html": "text/html; charset=utf-8",
                ".svg": "image/svg+xml",
            }.get(suffix, "application/octet-stream")
            self._send_bytes(200, ctype, target.read_bytes())
            return

        if path == "/api/status":
            self._send_json(
                200,
                {
                    "ok": True,
                    "version": VERSION,
                    "default_max_turns": DEFAULT_MAX_TURNS,
                    "bridge": check_bridge_status(),
                    "cases": build_public_cases(),
                },
            )
            return

        self._send_json(404, {"ok": False, "error": "接口不存在"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()
        except Exception:
            self._send_json(400, {"ok": False, "error": "请求数据格式不正确，请刷新页面后重试。"})
            return

        if path == "/api/test-api":
            res = test_api_connection(body.get("api_config"))
            self._send_json(200 if res.get("ok") else 400, res)
            return

        if path == "/api/reveal":
            case_id = str(body.get("case_id", "")).strip()
            custom_case = body.get("custom_case")
            if case_id == "custom" and isinstance(custom_case, dict):
                truth = str(custom_case.get("truth", "")).strip() or "（自定义嫌疑人未填写隐藏真相）"
                evs = custom_case.get("evidences") if isinstance(custom_case.get("evidences"), list) else synthesize_custom_evidences()
                key_ids = [ev["id"] for ev in evs if ev.get("is_key")]
                self._send_json(200, {"ok": True, "truth": truth, "key_evidence_ids": key_ids})
                return
            case_data = CASES_BY_ID.get(case_id)
            if not case_data:
                self._send_json(404, {"ok": False, "error": "未找到对应的案件档案。"})
                return
            key_ids = [ev["id"] for ev in case_data.get("evidences", []) if ev.get("is_key")]
            self._send_json(200, {"ok": True, "truth": case_data["truth"], "key_evidence_ids": key_ids})
            return

        if path == "/api/interrogate":
            question = str(body.get("question", "")).strip()
            tactic = str(body.get("tactic", "normal")).strip()
            if tactic not in ("normal", "slam_table", "offer_coffee", "fake_confession"):
                tactic = "normal"
            evidence_id = body.get("evidence_id")
            evidence_id = str(evidence_id).strip() if evidence_id else None
            wiretap = bool(body.get("wiretap", False))
            used_evidences = (
                [str(x) for x in body.get("used_evidences", [])]
                if isinstance(body.get("used_evidences"), list)
                else []
            )

            # Allow submitting with evidence or special tactic even if text is short
            if not question:
                if evidence_id or tactic != "normal":
                    question = "（直接亮出动作/证物盯着对方）解释一下这个！"
                else:
                    self._send_json(400, {"ok": False, "error": "请先输入问题，或选中一件证物/战术动作后发问。"})
                    return

            mode = str(body.get("mode", "demo")).strip()
            if mode not in ("demo", "bridge", "api"):
                self._send_json(400, {"ok": False, "error": "不支持的运行模式。"})
                return

            case_id = str(body.get("case_id", "intern_db")).strip()
            custom_case = body.get("custom_case")
            if case_id == "custom" and isinstance(custom_case, dict):
                evs = synthesize_custom_evidences()
                case_data = {
                    "id": "custom",
                    "suspect_name": str(custom_case.get("suspect_name", "神秘嫌疑人")).strip() or "神秘嫌疑人",
                    "suspect_role": str(custom_case.get("suspect_role", "未知身份")).strip() or "未知身份",
                    "brief": str(custom_case.get("brief", "")).strip(),
                    "truth": str(custom_case.get("truth", "")).strip(),
                    "evidences": evs,
                }
            else:
                case_data = CASES_BY_ID.get(case_id)
                if not case_data:
                    self._send_json(404, {"ok": False, "error": "未找到该案件，请重新选择案件。"})
                    return

            try:
                turn = clamp(int(body.get("turn", 1)), 1, 20)
                max_turns = clamp(int(body.get("max_turns", DEFAULT_MAX_TURNS)), 1, 20)
                current_breakdown = clamp(int(body.get("current_breakdown", 0)), 0, 100)
                current_pressure = clamp(int(body.get("current_pressure", 0)), 0, 100)
                current_heart_rate = clamp(int(body.get("current_heart_rate", 76)), 60, 185)
            except Exception:
                turn, max_turns, current_breakdown, current_pressure, current_heart_rate = 1, DEFAULT_MAX_TURNS, 0, 0, 76

            history = body.get("history") if isinstance(body.get("history"), list) else []
            ev_info = evaluate_tactics(
                case_data, question, tactic, evidence_id, used_evidences, current_breakdown, current_heart_rate
            )

            if mode == "demo":
                res = run_demo_turn(
                    case_data, question, turn, max_turns, current_breakdown, current_pressure,
                    current_heart_rate, history, ev_info, used_evidences, wiretap
                )
            elif mode == "bridge":
                res = run_bridge_turn(
                    case_data, question, turn, max_turns, current_breakdown, current_pressure,
                    history, ev_info, used_evidences, wiretap
                )
            else:
                res = run_api_turn(
                    case_data, question, turn, max_turns, current_breakdown, current_pressure,
                    history, ev_info, used_evidences, wiretap, body.get("api_config")
                )

            self._send_json(200 if res.get("ok") else 400, res)
            return

        self._send_json(404, {"ok": False, "error": "接口不存在"})


def main():
    parser = argparse.ArgumentParser(description="AI 审讯室 v2.0 本地服务（零依赖 Python 3.12）")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8788")), help="端口（默认 8788）")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), InterrogationHandler)
    print(f"==========================================")
    print(f"  🕵️  AI 审讯室 v{VERSION} 已启动！")
    print(f"  👉  浏览器访问: http://{args.host}:{args.port}")
    print(f"  按 Ctrl+C 可随时关闭服务")
    print(f"==========================================", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭 AI 审讯室服务...", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
