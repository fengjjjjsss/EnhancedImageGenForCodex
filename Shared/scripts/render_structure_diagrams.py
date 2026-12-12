"""Render finite, hand-authored structural diagrams; no image-generation engine.

These are projection sketches, not calibrated cameras, 3D rigs or anatomy ground truth.
Existing files are never overwritten unless --overwrite is explicitly requested.
"""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = ROOT / 'Shared/assets/structures'
SIZE = (1024, 768)
INK = '#26394a'
NEAR = '#d47835'
FAR = '#517fa6'
WING = '#678b70'
GRID = '#e8edf0'
PAPER = '#fafaf7'

CATALOG = {
    'standing_neutral': {
        'type': 'humanoid', 'name': '自然站立结构',
        'summary': '正面中立站姿，双臂下垂，与躯干略分离，双脚形成稳定支撑面。',
        'recommended_use': ['角色全身立绘的中立动作', '验证主体身份和画风分离，不额外引入复杂动作'],
        'camera_angle': '近似正面、平视，弱透视；未标定具体焦距。',
        'body_orientation': '胸廓和骨盆面向画面正前方，头部不额外扭转。',
        'limb_notes': ['图上左臂对应角色右臂，右臂对应角色左臂。', '双手不贴住腰部，双膝自然伸展，脚底落在同一地面。'],
        'perspective_notes': '仅用关节尺寸和左右色区表达投影；不要从图中借用头身比或肢体粗细。',
        'tags': ['neutral', 'standing', 'front', 'full_body'],
        'head': (500, 150), 'neck': (500, 230), 'shoulders': [(420, 250), (580, 250)],
        'elbows': [(390, 365), (610, 365)], 'hands': [(380, 475), (620, 475)],
        'hips': [(455, 430), (545, 430)], 'knees': [(450, 550), (550, 550)], 'feet': [(435, 675), (565, 675)],
        'note': 'FRONT / RELAXED / ARMS SEPARATE',
    },
    'running': {
        'type': 'humanoid', 'name': '奔跑结构',
        'summary': '近侧视跑步瞬间，躯干前倾，对侧手臂和前抬腿形成摆动关系。',
        'recommended_use': ['单主体奔跑动作', '检查手脚交替关系与运动方向'],
        'camera_angle': '侧面略偏三分之四，平视；运动方向为画面右。',
        'body_orientation': '胸廓前倾朝画面右，骨盆跟随前移，头部看向运动方向。',
        'limb_notes': ['画面右侧前抬腿屈膝，另一腿向后伸展。', '手臂与对侧腿交替摆动；不要将重叠远侧肢体画成额外肢体。'],
        'perspective_notes': '远侧关节用蓝色标注，近侧用橙色；这是示意遮挡层，不是精确深度。',
        'tags': ['running', 'side', 'motion_right', 'alternating_limbs'],
        'head': (620, 160), 'neck': (590, 235), 'shoulders': [(555, 255), (610, 265)],
        'elbows': [(705, 310), (475, 325)], 'hands': [(755, 245), (420, 250)],
        'hips': [(505, 425), (550, 440)], 'knees': [(410, 540), (670, 440)], 'feet': [(280, 600), (690, 590)],
        'note': 'SIDE / RUN RIGHT / ALTERNATING LIMBS', 'arrow': [(730, 525), (900, 525)],
    },
    'sword_attack': {
        'type': 'humanoid', 'name': '持剑斜劈结构',
        'summary': '三分之四视角弓步斜劈，双手握同一剑柄，前后腿形成承重差。',
        'recommended_use': ['双手持剑斜劈', '检查双手与单一道具接触关系'],
        'camera_angle': '平视偏三分之四，身体朝画面右前方。',
        'body_orientation': '胸廓随斜劈转向画面右前方，骨盆保持弓步支撑。',
        'limb_notes': ['双手在同一剑柄相邻位置，不生成两把剑。', '前腿屈膝承重，后腿向画面左后侧伸展，后脚不浮空。'],
        'perspective_notes': '剑刃是动作方向标记，不指定武器外观；剑长和人物比例由主体及任务决定。',
        'tags': ['sword', 'two_handed', 'lunge', 'diagonal_attack'],
        'head': (475, 185), 'neck': (480, 260), 'shoulders': [(415, 285), (535, 275)],
        'elbows': [(500, 330), (605, 280)], 'hands': [(620, 355), (645, 365)],
        'hips': [(435, 445), (530, 450)], 'knees': [(330, 565), (660, 535)], 'feet': [(235, 675), (690, 675)],
        'note': '3/4 / ONE SWORD / SHARED GRIP', 'sword': [(615, 350), (840, 465)],
    },
    'low_lunge': {
        'type': 'humanoid', 'name': '低位弓步结构',
        'summary': '重心降低的侧向低弓步，一腿深屈，另一腿伸直，手臂分开维持平衡。',
        'recommended_use': ['低位闪避或蓄力', '检查支撑腿、髋部高度与重心'],
        'camera_angle': '平视侧前方，不使用俯视或极端广角。',
        'body_orientation': '躯干朝画面右并略前倾，骨盆低于普通站姿。',
        'limb_notes': ['画面右侧腿深屈膝承重，画面左腿伸展。', '脚跟和前脚掌均保持明确接地；双手不与膝盖混合。'],
        'perspective_notes': '低姿态来自关节构型，不应把主体整体压矮；保持原主体肢体长度。',
        'tags': ['low_lunge', 'low_center_of_gravity', 'side_front', 'grounded'],
        'head': (600, 285), 'neck': (560, 360), 'shoulders': [(490, 375), (610, 390)],
        'elbows': [(400, 420), (675, 465)], 'hands': [(325, 340), (725, 430)],
        'hips': [(455, 510), (540, 515)], 'knees': [(320, 585), (690, 565)], 'feet': [(190, 675), (650, 675)],
        'note': 'LOW LUNGE / KEEP LIMB LENGTH / FEET GROUNDED',
    },
    'seated_side': {
        'type': 'humanoid', 'name': '侧坐结构',
        'summary': '侧面坐在无装饰方凳上，躯干直立，髋膝约直角，双脚接地。',
        'recommended_use': ['侧面坐姿', '检查臀部支撑面、膝部与脚部高度'],
        'camera_angle': '近侧面、平视，面向画面右。',
        'body_orientation': '胸廓直立朝画面右，骨盆坐在水平支撑面。',
        'limb_notes': ['双大腿向前延伸，下腿近垂直；远侧腿略错开以便识别。', '双手自然置于大腿上，不穿过座面或膝盖。'],
        'perspective_notes': '方凳只表示支撑平面，不要求继承凳子造型；勿将坐姿投影当成短腿身份。',
        'tags': ['seated', 'side', 'stool', 'right_angle_knee'],
        'head': (485, 160), 'neck': (480, 240), 'shoulders': [(450, 270), (505, 270)],
        'elbows': [(475, 365), (550, 360)], 'hands': [(585, 440), (620, 455)],
        'hips': [(455, 450), (500, 465)], 'knees': [(640, 465), (685, 480)], 'feet': [(640, 675), (700, 675)],
        'note': 'SIDE / SEATED / SUPPORT PLANE', 'seat': [405, 475, 570, 675],
    },
    'over_shoulder_turn': {
        'type': 'humanoid', 'name': '回头过肩结构',
        'summary': '背面三分之四站姿，胸廓保持背向，头颈转回朝镜头，形成过肩视线。',
        'recommended_use': ['背身回望', '区分头部朝向与胸廓朝向'],
        'camera_angle': '背面偏三分之四、平视，观察一侧肩后方。',
        'body_orientation': '骨盆和胸廓背向镜头略偏画面右，头向画面左回转。',
        'limb_notes': ['双臂保持放松，不随回头动作变成双臂交叉。', '两腿站立支撑，远侧腿略收窄；头的回转不要求不合理扭颈。'],
        'perspective_notes': '胸廓上的BACK文字是结构注记，不得成为成图文字或服饰图案；头朝向箭头与身体箭头分开。',
        'tags': ['over_shoulder', 'back_three_quarter', 'head_torso_decoupled', 'standing'],
        'head': (475, 155), 'neck': (515, 235), 'shoulders': [(445, 260), (590, 275)],
        'elbows': [(405, 385), (610, 390)], 'hands': [(430, 490), (630, 490)],
        'hips': [(470, 435), (560, 445)], 'knees': [(470, 555), (580, 560)], 'feet': [(450, 675), (610, 675)],
        'note': 'BACK 3/4 / HEAD LOOKS BACK / TORSO STAYS BACK', 'head_turn': True,
    },
    'dragon_standing_side': {
        'type': 'dragon', 'name': '四足双翼龙侧站结构',
        'summary': '侧面静止四足龙，前后肢各一对，双翼作为独立翼对折叠于背部。',
        'recommended_use': ['六附肢龙的侧面全身构图', '检查四足与双翼分离、尾巴完整'],
        'camera_angle': '近侧面平视，头朝画面右，尾朝画面左。',
        'body_orientation': '脊柱近水平，颈部向右上方抬起，四足接地。',
        'limb_notes': ['四条步行腿与两片翼独立存在，共六附肢。', '蓝色为远侧腿与翼，橙色为近侧腿；重叠线不是额外肢体。'],
        'perspective_notes': '用错位和色区表达遮挡；翼膜不继承身份形状、颜色或鳞片。',
        'tags': ['dragon', 'six_appendages', 'side', 'standing', 'folded_wings'],
        'note': 'DRAGON = 4 LEGS + 2 WINGS / SIDE',
    },
    'dragon_roar_front': {
        'type': 'dragon', 'name': '四足双翼龙正面咆哮结构',
        'summary': '低机位正面龙，颈部上抬、颌部张开，四足支撑且双翼向两侧展开。',
        'recommended_use': ['正面咆哮', '检查近远肢体重叠及张口方向'],
        'camera_angle': '正面略低机位，弱透视；不是鱼眼。',
        'body_orientation': '胸廓朝镜头，颈部上举，头部略向上。',
        'limb_notes': ['近侧前腿分开支撑，远侧后腿用蓝色示意，不把后腿误当第二对前腿。', '双翼独立于四条腿，张口只决定颌部动作。'],
        'perspective_notes': '正面缩短使身体纵深压缩，尾部部分遮挡；不要将投影缩短解释为短躯体身份。',
        'tags': ['dragon', 'front', 'roar', 'low_angle', 'six_appendages'],
        'note': 'FRONT ROAR / 4 LEGS + 2 WINGS / LOW CAMERA',
    },
    'wyvern_takeoff': {
        'type': 'dragon', 'name': '双足翼龙起飞结构',
        'summary': '双足翼龙起飞，双翼兼作前肢，下压翼面，双后肢蹬离地面。',
        'recommended_use': ['双足翼龙起飞', '检查翼作为前肢而不是额外增加前腿'],
        'camera_angle': '侧前三分之四略低角，运动方向右上。',
        'body_orientation': '脊柱斜向右上，头颈朝飞行方向，尾巴向左下平衡。',
        'limb_notes': ['只有两条后腿和两片前肢翼，共四附肢；不能另加一对前步行腿。', '后腿处于蹬地伸展与收起过渡，翼根从肩带发出。'],
        'perspective_notes': '远翼稍缩短，用蓝色显示；轮廓夸张只供动作阅读，不锁定翼形或身份比例。',
        'tags': ['wyvern', 'four_appendages', 'takeoff', 'wings_are_forelimbs'],
        'note': 'WYVERN = 2 LEGS + 2 FOREWINGS / TAKEOFF',
    },
    'aerial_dive': {
        'type': 'dragon', 'name': '四足双翼龙俯冲结构',
        'summary': '六附肢龙向画面右下俯冲，头部领先，双翼后掠，四足收向躯体。',
        'recommended_use': ['空中俯冲', '检查飞行方向、翼面与收拢腿的分离'],
        'camera_angle': '侧面偏三分之四，略从上方观察。',
        'body_orientation': '脊柱斜向右下，头颈对准俯冲方向，尾巴向左上延伸。',
        'limb_notes': ['四足收拢仍保持前后各一对，翼为额外一对附肢。', '远侧腿用蓝色错位表示，不能把后掠翼骨当腿。'],
        'perspective_notes': '斜向投影和缩短仅控制动作、相机；不借用中立躯干长度或翼展作为主体身份。',
        'tags': ['dragon', 'aerial_dive', 'six_appendages', 'motion_down_right'],
        'note': 'DRAGON DIVE / 4 TUCKED LEGS + 2 WINGS',
    },
    'quadruped_charge': {
        'type': 'quadruped', 'name': '四足冲锋结构',
        'summary': '无翼四足动物向画面右冲锋，头低、脊柱前倾，前后肢呈奔驰瞬间。',
        'recommended_use': ['四足怪物或动物冲锋', '检查四肢承重节奏及低头方向'],
        'camera_angle': '侧前方平视，运动方向画面右。',
        'body_orientation': '脊柱近水平且前低后高，头颈前探，尾巴向后保持平衡。',
        'limb_notes': ['只有四条步行腿，前后肢各一对，无翼。', '前腿一条前伸一条后收，后腿屈伸错开；不强制继承具体兽类蹄爪结构。'],
        'perspective_notes': '近侧橙色远侧蓝色用于阅读，侧向压缩不代表特定物种体型。',
        'tags': ['quadruped', 'charge', 'wingless', 'motion_right'],
        'note': 'QUADRUPED / 4 LEGS / CHARGE RIGHT / NO WINGS',
    },
    'tail_swing': {
        'type': 'creature', 'name': '四足长尾生物摆尾结构',
        'summary': '俯视偏三分之四的无翼四足长尾生物，躯体扭转，长尾向画面左侧横扫。',
        'recommended_use': ['长尾怪物摆尾', '检查躯干扭转和尾巴扫动范围'],
        'camera_angle': '略高三分之四观察，能看见背部与地面扫动路径。',
        'body_orientation': '头朝画面右上，胸廓和骨盆略错位，尾根从骨盆后方连续发出。',
        'limb_notes': ['四足形成较宽支撑，靠近摆尾一侧后腿略收。', '尾巴连续单条，不从胸部、腿部或翼根发出；不额外增加翼。'],
        'perspective_notes': '扫动箭头只表达运动路径，不是第二条尾巴；远近关系为概念示意。',
        'tags': ['creature', 'tail_swing', 'quadruped', 'high_three_quarter', 'wingless'],
        'note': 'TAIL SWING / ONE CONTINUOUS TAIL / NO WINGS',
    },
}


def font(size):
    try:
        return ImageFont.truetype('DejaVuSans.ttf', size)
    except OSError:
        return ImageFont.load_default(size=size)


def line(draw, points, color=INK, width=9):
    draw.line(points, fill=color, width=width, joint='curve')


def joint(draw, point, color=INK, radius=9):
    x, y = point
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=PAPER, outline=color, width=3)


def arrow(draw, start, end, color='#9c4b51', width=5):
    import math
    line(draw, [start, end], color, width)
    angle = math.atan2(end[1]-start[1], end[0]-start[0])
    side = 18
    a = (end[0]-side*math.cos(angle-.55), end[1]-side*math.sin(angle-.55))
    b = (end[0]-side*math.cos(angle+.55), end[1]-side*math.sin(angle+.55))
    draw.polygon([end, a, b], fill=color)


def polygon(draw, points, fill, outline=INK, width=4):
    draw.polygon(points, fill=fill)
    line(draw, points+[points[0]], outline, width)


def limb(draw, points, color):
    line(draw, points, color, 10)
    for p in points:
        joint(draw, p, color)


def wing(draw, root, tips, color=WING):
    polygon(draw, [root]+tips, '#dce7dd', color, 5)
    for tip in tips[:-1]:
        line(draw, [root, tip], color, 4)
    joint(draw, root, color)


def canvas(asset_id, data):
    image = Image.new('RGB', SIZE, PAPER)
    draw = ImageDraw.Draw(image)
    for x in range(64, 1000, 64):
        line(draw, [(x, 100), (x, 704)], GRID, 1)
    for y in range(128, 705, 64):
        line(draw, [(40, y), (984, y)], GRID, 1)
    draw.text((28, 16), asset_id.upper().replace('_', ' '), font=font(27), fill=INK)
    draw.text((28, 52), data['note'], font=font(17), fill=INK)
    draw.text((28, 727), 'STRUCTURE ONLY | NEAR: ORANGE  FAR: BLUE  WING: GREEN | CAMERA NOT CALIBRATED', font=font(16), fill=INK)
    return image, draw


def draw_humanoid(draw, data):
    if 'seat' in data:
        x0,y0,x1,y1 = data['seat']
        line(draw, [(x0,y0),(x1,y0),(x1,y1)], '#a3a9a9', 9)
        line(draw, [(x0,y0),(x0,y1)], '#a3a9a9', 9)
    shoulders, hips = data['shoulders'], data['hips']
    polygon(draw, [shoulders[0], shoulders[1], hips[1], hips[0]], '#e3e8e8', INK, 5)
    line(draw, [data['neck'], tuple((a+b)//2 for a,b in zip(*shoulders))], INK, 8)
    for i,color in [(1,FAR),(0,NEAR)]:
        limb(draw, [shoulders[i],data['elbows'][i],data['hands'][i]], color)
        limb(draw, [hips[i],data['knees'][i],data['feet'][i]], color)
        x,y=data['feet'][i]
        line(draw, [(x-15,y),(x+30,y)],color,10)
    x,y=data['head']
    draw.ellipse((x-37,y-48,x+37,y+48), fill='#e6e8e4',outline=INK,width=5)
    line(draw,[data['neck'],(x,y+45)],INK,8)
    if data.get('head_turn'):
        draw.text((485,335),'BACK',font=font(21),fill=INK)
        arrow(draw,(515,165),(410,160))
        arrow(draw,(560,350),(655,365),FAR)
        draw.text((295,130),'HEAD',font=font(17),fill=INK)
        draw.text((655,365),'TORSO',font=font(17),fill=FAR)
    elif data['type']=='humanoid' and data['tags'][0] in ['running','seated']:
        arrow(draw,(x+15,y),(x+70,y),INK,3)
    if 'sword' in data:
        a,b=data['sword'];line(draw,[a,b],INK,13)
        line(draw,[(a[0]-12,a[1]+22),(a[0]+17,a[1]-18)],NEAR,7)
        draw.text((805,485),'ONE BLADE',font=font(17),fill=INK)
    if 'arrow' in data:
        arrow(draw,*data['arrow'])
    line(draw,[(135,690),(880,690)],'#b5bbbc',3)


def draw_creature(draw, asset_id):
    if asset_id=='dragon_standing_side':
        wing(draw,(555,350),[(425,205),(315,235),(380,375)],FAR)
        limb(draw,[(450,430),(405,545),(415,635)],FAR)
        limb(draw,[(650,420),(675,545),(710,635)],FAR)
        draw.ellipse((365,340,715,485),fill='#e3e8e8',outline=INK,width=5)
        line(draw,[(695,390),(755,290),(810,250)],INK,22)
        polygon(draw,[(795,215),(880,230),(905,265),(800,282)],'#e3e8e8')
        line(draw,[(380,415),(260,450),(145,400),(95,325)],INK,17)
        wing(draw,(545,350),[(455,170),(365,210),(440,375)],WING)
        limb(draw,[(420,445),(365,555),(350,650)],NEAR)
        limb(draw,[(670,440),(630,560),(650,650)],NEAR)
        line(draw,[(110,670),(925,670)],'#b5bbbc',3)
    elif asset_id=='dragon_roar_front':
        wing(draw,(440,350),[(235,195),(130,285),(175,440),(360,410)],WING)
        wing(draw,(580,350),[(785,195),(895,285),(850,440),(665,410)],WING)
        limb(draw,[(450,470),(385,540),(360,625)],FAR)
        limb(draw,[(570,470),(640,540),(665,625)],FAR)
        draw.ellipse((380,340,645,540),fill='#e3e8e8',outline=INK,width=5)
        polygon(draw,[(470,355),(460,260),(480,190),(545,190),(565,265),(550,355)],'#e3e8e8')
        polygon(draw,[(455,180),(485,120),(550,120),(580,180)],'#e3e8e8')
        polygon(draw,[(460,215),(485,260),(545,260),(575,215)],'#e3e8e8')
        draw.text((465,185),'OPEN',font=font(18),fill=INK)
        limb(draw,[(420,425),(390,530),(405,665)],NEAR)
        limb(draw,[(605,425),(635,530),(620,665)],NEAR)
        line(draw,[(510,520),(545,590),(590,625)],INK,14)
    elif asset_id=='wyvern_takeoff':
        wing(draw,(615,325),[(625,500),(790,565),(835,435),(725,350)],FAR)
        line(draw,[(430,445),(300,505),(205,500),(100,555)],INK,16)
        polygon(draw,[(400,425),(480,350),(650,300),(705,360),(565,455),(460,480)],'#e3e8e8')
        line(draw,[(670,330),(745,250),(800,220)],INK,23)
        polygon(draw,[(780,190),(865,175),(900,210),(815,245)],'#e3e8e8')
        limb(draw,[(480,445),(510,535),(450,625)],FAR)
        limb(draw,[(430,460),(385,550),(300,635)],NEAR)
        wing(draw,(600,335),[(520,535),(635,630),(760,585),(700,430)],WING)
        arrow(draw,(770,320),(900,265))
        draw.text((160,655),'2 HINDLEGS / NO EXTRA FORELEGS',font=font(20),fill=INK)
    elif asset_id=='aerial_dive':
        wing(draw,(565,325),[(350,180),(180,230),(355,340)],FAR)
        line(draw,[(425,320),(325,260),(200,170),(120,130)],INK,17)
        polygon(draw,[(390,300),(455,260),(655,390),(615,475),(470,405)],'#e3e8e8')
        limb(draw,[(440,335),(485,390),(440,425)],FAR)
        limb(draw,[(615,410),(660,440),(620,475)],FAR)
        line(draw,[(640,420),(720,480),(780,545)],INK,25)
        polygon(draw,[(770,500),(850,535),(880,590),(795,585)],'#e3e8e8')
        wing(draw,(565,350),[(335,370),(170,475),(390,465)],WING)
        limb(draw,[(425,345),(450,415),(400,460)],NEAR)
        limb(draw,[(600,425),(620,490),(575,510)],NEAR)
        arrow(draw,(805,625),(920,695))
    elif asset_id=='quadruped_charge':
        limb(draw,[(420,405),(340,490),(280,545)],FAR)
        limb(draw,[(630,400),(610,500),(520,555)],FAR)
        draw.ellipse((335,300,710,455),fill='#e3e8e8',outline=INK,width=5)
        line(draw,[(675,375),(760,405),(810,455)],INK,28)
        polygon(draw,[(785,415),(875,435),(900,485),(810,500)],'#e3e8e8')
        line(draw,[(350,370),(245,345),(150,275)],INK,14)
        limb(draw,[(430,420),(385,520),(460,620)],NEAR)
        limb(draw,[(650,415),(755,520),(830,570)],NEAR)
        arrow(draw,(750,620),(920,620))
    elif asset_id=='tail_swing':
        limb(draw,[(460,405),(385,455),(335,535)],FAR)
        limb(draw,[(620,330),(680,315),(730,340)],FAR)
        polygon(draw,[(390,410),(470,320),(610,290),(710,385),(610,490),(460,505)],'#e3e8e8')
        line(draw,[(670,350),(745,295),(790,255)],INK,26)
        polygon(draw,[(775,215),(855,195),(900,235),(810,280)],'#e3e8e8')
        limb(draw,[(440,470),(410,570),(460,650)],NEAR)
        limb(draw,[(665,400),(740,455),(755,540)],NEAR)
        line(draw,[(410,455),(310,490),(200,450),(145,360),(210,285)],INK,23)
        arrow(draw,(180,535),(95,460))
        draw.text((85,585),'SWEEP DIRECTION',font=font(18),fill='#9c4b51')


def render(asset_id, output):
    data = CATALOG[asset_id]
    image, draw = canvas(asset_id, data)
    if data['type']=='humanoid':
        draw_humanoid(draw,data)
    else:
        draw_creature(draw,asset_id)
    image.save(output,'PNG')
    return {'structure_id':asset_id,'path':str(output),'size':list(SIZE),'sha256':hashlib.sha256(output.read_bytes()).hexdigest()}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id',choices=sorted(CATALOG),action='append',help='Repeat to render selected entries; default is all twelve.')
    parser.add_argument('--output-directory',type=Path,help='Optional review/export directory; defaults to each registered candidate directory.')
    parser.add_argument('--overwrite',action='store_true')
    args=parser.parse_args(argv)
    jobs=[]
    for asset_id in args.id or CATALOG:
        data=CATALOG[asset_id]
        path=(args.output_directory/asset_id if args.output_directory else LIBRARY/data['type']/asset_id/'candidates')/'structure.png'
        if path.exists() and not args.overwrite:
            parser.error(f'Output exists: {path}; use a different directory or explicit --overwrite.')
        jobs.append((asset_id,path))
    results=[]
    for asset_id,path in jobs:
        path.parent.mkdir(parents=True,exist_ok=True)
        results.append(render(asset_id,path))
    print(json.dumps({'renderer':'Pillow deterministic geometry','generative_engine':None,'outputs':results},ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
