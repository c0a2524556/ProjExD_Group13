import functools
import glob
import math
import os
import random
import sys
import pygame as pg


WIDTH = 1100  # ゲームウィンドウの幅
HEIGHT = 650  # ゲームウィンドウの高さ
FPS = 50  # 1秒あたりのフレーム数
TILE = 40  # 地面や足場のタイル1枚の大きさ
GROUND_Y = 530  # 高さ0の地面の表面のy座標
FRAGILE_TIME = 30  # 崩れる足場に乗ってから，なくなるまでのフレーム数
GRAVITY = 1  # 1フレームごとに増える落下速度
MAX_FALL = 18  # 落下速度の上限
COURSE_TIME = 240  # コースの制限時間（秒）
FIRST_CREDIT = 1  # 最初に持っている単位（残機）の数
COIN_PER_CREDIT = 50  # 1単位と交換されるコインの枚数

WHITE = (255, 255, 255)
BLACK = (26, 26, 26)
BLUE = (0, 23, 193)
SKY = (217, 230, 255)
SUNSET = (255, 205, 160)

os.chdir(os.path.dirname(os.path.abspath(__file__)))


# ============================================================
# コースのデータ
# ============================================================
CHUNK_WIDTH = 1200  # コースの部品1つの幅

# コースの部品．xは部品の左端からの距離，高さは高さ0の地面からの距離で書く
#   ground ：（左端のx，右端のx，地面の高さ）　書いていない範囲は穴になる
#   block  ：（左端のx，上面の高さ，幅）　空中の足場
#   fragile：（左端のx，上面の高さ，幅）　乗ると少しあとに崩れる足場
#   spring ：（左端のx，置く高さ）　乗ると高く跳ぶジャンプ台
#   coin   ：（左端のx，高さ，枚数）　横に40間隔で並べる
#   credit ：（x，高さ）　落ちている単位
#   enemy  ：（敵の名前，x，高さ）　名前はENEMY_CLASSESに書いたもの
CHUNKS: dict[str, dict[str, list]] = {
    "正門前": {  # 安全な場所で，移動とジャンプに慣れる
        "ground": [(0, 760, 0), (760, 920, 40), (920, 1200, 0)],
        "coin": [(480, 40, 4), (760, 90, 4)],
    },
    "ゴキブリ通り": {  # 足の速い敵．台の上に逃げてもよい
        "ground": [(0, 1200, 0)],
        "block": [(360, 140, 200)],
        "coin": [(380, 180, 4), (800, 40, 3)],
        "enemy": [("gokiburi", 1000, 0)],
    },
    "くぼみと穴": {  # 落ちても平気なくぼみで練習してから，本物の穴を跳ぶ
        "ground": [(0, 280, 0), (280, 400, -80), (400, 760, 0), (880, 1200, 0)],
        "coin": [(280, 130, 3), (760, 160, 3)],
    },
    "蜂の飛び石": {  # 高さの違う島を渡る
        "ground": [(0, 240, 0), (360, 600, 40), (720, 920, 80), (1040, 1200, 0)],
        "coin": [(250, 170, 3), (610, 210, 3)],
        "enemy": [("hachi", 760, 210)],
    },
    "二階建て": {  # 上の道は単位があるが，床が崩れる．下の道は安全だが敵が走る
        "ground": [(0, 1200, 0)],
        "block": [(160, 140, 120), (360, 280, 120), (800, 280, 120)],
        "fragile": [(520, 280, 80), (680, 280, 80)],
        "coin": [(360, 320, 3), (520, 330, 2), (680, 330, 2)],
        "credit": [(860, 320)],
        "enemy": [("gokiburi", 1150, 0)],
    },
    "蜘蛛の門": {  # 蜘蛛が上がった瞬間に，下を走り抜ける
        "ground": [(0, 1200, 0)],
        "coin": [(560, 40, 3), (940, 40, 3)],
        "enemy": [("kumo", 440, 0), ("kumo", 820, 0)],
    },
    "崩れる廊下": {  # 立ち止まると落ちる
        "ground": [(0, 280, 0), (960, 1200, 0)],
        "fragile": [(320, 40, 120), (520, 80, 120), (720, 40, 160)],
        "coin": [(330, 100, 3), (530, 140, 3), (740, 100, 3)],
    },
    "学務課前": {  # 中間地点．ここには敵を出さない
        "ground": [(0, 1200, 0)],
        "coin": [(620, 40, 4)],
    },
    "ヘビの丘": {  # 毒をよけながら，丘を登る
        "ground": [(0, 240, 0), (240, 440, 80), (440, 800, 160), (800, 960, 80), (960, 1200, 0)],
        "coin": [(280, 120, 3), (840, 120, 2)],
        "enemy": [("hebi", 720, 160)],
    },
    "熊の檻": {  # 倒せない熊．ジャンプ台か足場で上を通る
        "ground": [(0, 1200, 0)],
        "block": [(320, 140, 120), (480, 220, 440)],
        "spring": [(200, 0)],
        "coin": [(520, 260, 8)],
        "enemy": [("kuma", 700, 0)],
    },
    "大ジャンプ": {  # ジャンプ台で，高い崖へ跳び移る
        "ground": [(0, 320, 0), (480, 800, 160), (800, 1200, 0)],
        "spring": [(260, 0)],
        "coin": [(340, 300, 4), (600, 200, 3)],
        "enemy": [("hachi", 1150, 130)],
    },
    "カマキリの階段": {  # 飛んでくる鎌を跳びこえながら登る
        "ground": [(0, 320, 0), (320, 520, 40), (520, 720, 80), (840, 1200, 0)],
        "coin": [(340, 90, 3), (540, 130, 3), (720, 230, 3)],
        "enemy": [("kamakiri", 1040, 0)],
    },
    "最後の直線": {  # 教授室の前
        "ground": [(0, 1200, 0)],
        "block": [(280, 140, 160)],
        "coin": [(280, 180, 4)],
        "enemy": [("gokiburi", 720, 0)],
    },
}

# 区間ごとの部品の並び．部品は全部で13個で，止まらずに進むと約1分で教授室に着く
# 各区間の最初の部品には建物が立つので，左端から420までは平らにしておく
COURSE: list[list[str]] = [
    ["正門前", "ゴキブリ通り", "くぼみと穴", "蜂の飛び石", "二階建て", "蜘蛛の門", "崩れる廊下"],
    ["学務課前", "ヘビの丘", "熊の檻", "大ジャンプ", "カマキリの階段", "最後の直線"],
]
PLACES = ["正門", "学務課"]  # 各区間の始まりにある場所
CHECKPOINT = "学務課"  # 中間地点にする場所（ここだけ）


# ============================================================
# 画像・文字・音の関数
# ============================================================
@functools.lru_cache(maxsize=None)
def load_image(name: str, height: int | None = None) -> pg.Surface:
    """
    figフォルダの画像を読み込む関数．同じ画像は2回目から読み込みを省く
    引数1 name：拡張子を除いた画像ファイル名
    引数2 height：表示する高さ（省略すると元の大きさ．縦横比は変えない）
    戻り値：画像Surface
    """
    img = pg.image.load(f"fig/{name}.png").convert_alpha()
    if height is not None and img.get_height() != height:
        width = round(img.get_width()*height/img.get_height())
        img = pg.transform.smoothscale(img, (width, height))
    return img


@functools.lru_cache(maxsize=None)
def load_font(size: int) -> pg.font.Font:
    """
    日本語フォントを読み込む関数
    引数 size：文字の大きさ
    戻り値：フォント
    """
    return pg.font.Font("font/NotoSansJP-Bold.ttf", size)


def draw_text(screen: pg.Surface, text: str, size: int, center: tuple[int, int],
              color: tuple[int, int, int] = BLACK):
    """
    文字を画面に描く関数
    引数1 screen：画面Surface
    引数2 text：描く文字列
    引数3 size：文字の大きさ
    引数4 center：文字列の中心座標
    引数5 color：文字の色
    """
    img = load_font(size).render(text, True, color)
    screen.blit(img, img.get_rect(center=center))


@functools.lru_cache(maxsize=None)
def load_sounds(name: str) -> list[pg.mixer.Sound]:
    """
    soundフォルダから，名前が合うmp3をすべて読み込む関数
    「name.mp3」のほか，「name_1.mp3」「name_2.mp3」のように番号を付けて複数置ける
    引数 name：番号と拡張子を除いた音声ファイル名
    戻り値：音のリスト（ファイルがないときや，音を出せないPCでは空のリスト）
    """
    if pg.mixer.get_init() is None:
        return []
    paths = glob.glob(f"sound/{name}.mp3") + glob.glob(f"sound/{name}_[0-9]*.mp3")
    return [pg.mixer.Sound(path) for path in paths]


def play_sound(name: str):
    """
    効果音やセリフを鳴らす関数．複数あるときはランダムに1つ選ぶ
    ファイルがまだないときは何もしないので，録音の前でもゲームは動く
    引数 name：番号と拡張子を除いた音声ファイル名
    """
    sounds = load_sounds(name)
    if sounds:
        random.choice(sounds).play()


# ============================================================
# コース・残り時間などの状態
# ============================================================
class Stage:
    """
    横スクロールするコースに関するクラス
    """
    def __init__(self):
        """
        COURSEの並びどおりに部品をつなげて，コース全体を作る
        """
        self.grounds: list[pg.Rect] = []  # 地面
        self.blocks: list[pg.Rect] = []  # 空中の足場
        self.coin_places: list[tuple[int, int]] = []  # コインの中心座標
        self.credit_places: list[tuple[int, int]] = []  # 落ちている単位の中心座標
        self.fragiles: list[pg.Rect] = []  # 乗ると崩れる足場
        self.springs: list[pg.Rect] = []  # ジャンプ台
        self.enemy_places: list[tuple[str, int, int]] = []  # 敵の名前と，足もとの座標
        self.place_xs: list[int] = []  # PLACESの各場所のx座標
        self.scroll = 0  # 画面の左端が，コースのどこにあるか

        left = 0  # 次の部品を置くx座標
        for zone in COURSE:
            self.place_xs.append(left)
            for name in zone:
                self.add_chunk(CHUNKS[name], left)
                left += CHUNK_WIDTH
        self.width = left  # コース全体の幅
        self.solids: list[pg.Rect] = []  # 通り抜けられないもの
        self.breaking: dict[int, int] = {}  # 崩れかけの足場の番号と，残りフレーム数
        self.reset()
        self.start_x = 120  # 主人公のスタート地点
        self.goal_x = self.width - 300  # 教授室の扉のx座標
        self.check_x = self.place_xs[PLACES.index(CHECKPOINT)] + 240  # 中間地点（建物の前）のx座標

    def add_chunk(self, chunk: dict[str, list], left: int):
        """
        コースの部品を1つ追加する
        引数1 chunk：CHUNKSに書いた部品
        引数2 left：部品の左端のx座標
        """
        for start, end, high in chunk["ground"]:
            top = GROUND_Y - high
            self.grounds.append(pg.Rect(left+start, top, end-start, HEIGHT-top))
        for x, high, width in chunk.get("block", []):
            self.blocks.append(pg.Rect(left+x, GROUND_Y-high, width, 32))
        for x, high, num in chunk.get("coin", []):
            for i in range(num):
                self.coin_places.append((left+x+20+i*40, GROUND_Y-high))
        for x, high in chunk.get("credit", []):
            self.credit_places.append((left+x, GROUND_Y-high))
        for x, high, width in chunk.get("fragile", []):
            self.fragiles.append(pg.Rect(left+x, GROUND_Y-high, width, 32))
        for x, high in chunk.get("spring", []):
            self.springs.append(pg.Rect(left+x, GROUND_Y-high-24, 48, 24))
        for name, x, high in chunk.get("enemy", []):
            self.enemy_places.append((name, left+x, GROUND_Y-high))

    def reset(self):
        """
        崩れた足場を，すべて元に戻す
        """
        self.breaking = {}
        self.solids = self.grounds + self.blocks + self.fragiles

    def get_ground_y(self, x: int) -> int:
        """
        指定した場所の地面の高さを調べる
        引数 x：調べる場所のx座標
        戻り値：地面の表面のy座標（穴のときはGROUND_Y）
        """
        for ground in self.grounds:
            if ground.left <= x < ground.right:
                return ground.top
        return GROUND_Y

    def update(self, player: "Player"):
        """
        主人公が画面の左から3分の1に来るようにスクロールさせ，コースの仕掛けを動かす
        引数 player：主人公
        """
        self.scroll = player.rect.centerx - WIDTH//3
        self.scroll = max(0, min(self.scroll, self.width-WIDTH))  # コースの外は映さない

        for spring in self.springs:
            if player.vy >= 0 and player.rect.colliderect(spring):
                player.vy = -player.spring_power
                play_sound("spring")

        for i, rect in enumerate(self.fragiles):
            if i in self.breaking:
                self.breaking[i] -= 1
                if self.breaking[i] == 0:  # 時間が来たら，足場でなくなる
                    self.solids.remove(rect)
            elif player.on_ground and rect.colliderect(player.rect.move(0, 1)):
                self.breaking[i] = FRAGILE_TIME

    def draw(self, screen: pg.Surface):
        """
        背景，建物，地面，足場のうち，画面に入っているものだけを描く
        引数 screen：画面Surface
        """
        rate = self.scroll/(self.width-WIDTH)  # 進むほど，空を夕焼けの色に近づける
        screen.fill([round(a+(b-a)*rate) for a, b in zip(SKY, SUNSET)])
        far = self.scroll*3//10  # 遠くの校舎は，ゆっくり動かして奥行きを出す
        for i in range(far//260, (far+WIDTH)//260+1):
            high = 180 + i*70 % 130  # 校舎ごとに高さを変える
            pg.draw.rect(screen, (197, 215, 251), (i*260-far, GROUND_Y-high, 200, high))

        for name, x in zip(PLACES, self.place_xs):
            self.draw_building(screen, name, x+60-self.scroll)
        self.draw_building(screen, "教授室", self.goal_x-180-self.scroll)
        pg.draw.rect(screen, (138, 90, 43), (self.goal_x-45-self.scroll, GROUND_Y-130, 90, 130))

        view = pg.Rect(self.scroll, 0, WIDTH, HEIGHT)
        for rects, top_img, under_img in (
            (self.grounds, load_image("ground"), load_image("soil")),
            (self.blocks, load_image("block"), load_image("block")),
        ):
            for rect in rects:
                part = rect.clip(view)  # 画面に入っている部分だけを取り出す
                if part.width == 0:
                    continue
                first = rect.left + (part.left-rect.left)//TILE*TILE
                for x in range(first, part.right, TILE):
                    screen.blit(top_img, (x-self.scroll, rect.top))
                    for y in range(rect.top+TILE, rect.bottom, TILE):
                        screen.blit(under_img, (x-self.scroll, y))

        for spring in self.springs:
            screen.blit(load_image("spring"), spring.move(-self.scroll, 0))
        for i, rect in enumerate(self.fragiles):
            left = self.breaking.get(i, FRAGILE_TIME)
            if left <= 0:
                continue
            shake = left % 4 - 2 if left < FRAGILE_TIME else 0  # 崩れる前に，左右に揺らす
            for x in range(rect.left, rect.right, TILE):
                screen.blit(load_image("fragile"), (x-self.scroll+shake, rect.top))

    def draw_building(self, screen: pg.Surface, name: str, x: int):
        """
        看板の付いた建物を描く
        引数1 screen：画面Surface
        引数2 name：看板に書く場所の名前
        引数3 x：建物の左端の，画面上でのx座標
        """
        if x > WIDTH or x+360 < 0:  # 画面に入っていなければ描かない
            return
        if name == "正門":  # 門だけは，2本の柱にする
            for left in (x, x+310):
                pg.draw.rect(screen, (148, 148, 148), (left, GROUND_Y-320, 50, 320))
        else:
            pg.draw.rect(screen, (242, 242, 242), (x, GROUND_Y-320, 360, 320))
            pg.draw.rect(screen, (118, 118, 118), (x, GROUND_Y-320, 360, 320), 4)
            for i in range(4):  # 窓
                pg.draw.rect(screen, (112, 150, 248), (x+28+i*82, GROUND_Y-220, 56, 56))
        pg.draw.rect(screen, BLUE, (x+20, GROUND_Y-300, 320, 56))  # 看板
        draw_text(screen, name, 32, (x+180, GROUND_Y-272), WHITE)


class Status:
    """
    残り時間，コイン，単位に関するクラス
    """
    def __init__(self):
        """
        ゲーム開始時の状態にする
        """
        self.remain: float = COURSE_TIME  # 残り時間（秒）
        self.coin = 0
        self.credit = FIRST_CREDIT

    def add_coin(self, num: int):
        """
        コインを増やす．50枚集まったら1単位と交換する
        引数 num：増やす枚数
        """
        self.coin += num
        while self.coin >= COIN_PER_CREDIT:
            self.coin -= COIN_PER_CREDIT
            self.credit += 1
            play_sound("credit")

    def lose_coin(self, num: int):
        """
        コインを減らす．0枚より少なくはならない
        引数 num：減らす枚数
        """
        self.coin = max(0, self.coin-num)

    def draw(self, screen: pg.Surface):
        """
        画面の上に，残り時間，コイン，単位，時刻を表示する
        引数 screen：画面Surface
        """
        remain = max(0, math.ceil(self.remain))
        now = 17*60*60 - remain  # 締め切りの17:00から逆算した，ゲーム内の時刻（秒）
        pg.draw.rect(screen, BLUE, (0, 0, WIDTH, 56))
        for x, text in (
            (160, f"提出まで {remain//60}:{remain % 60:02}"),
            (430, f"コイン {self.coin}枚"),
            (660, f"単位 {self.credit}"),
            (910, f"時刻 {now//3600}:{now//60 % 60:02}"),
        ):
            draw_text(screen, text, 28, (x, 28), WHITE)


# ============================================================
# 主人公・敵・アイテム
# ============================================================
class Body(pg.sprite.Sprite):
    """
    重力を受けて動くもの（主人公と敵）の親クラス
    """
    def __init__(self, image: pg.Surface, size: tuple[int, int], midbottom: tuple[int, int]):
        """
        引数1 image：画像Surface
        引数2 size：当たり判定の大きさ（画像の大きさとは別に決められる）
        引数3 midbottom：足もとの中心座標
        """
        super().__init__()
        self.image = image
        self.rect = pg.Rect((0, 0), size)
        self.rect.midbottom = midbottom
        self.vx, self.vy = 0, 0
        self.on_ground = False  # 地面や足場に立っているか
        self.hit_wall = False  # 横の壁にぶつかったか

    def move(self, stage: Stage):
        """
        速度のぶんだけ動かし，地面や足場にめり込んだら押し戻す
        引数 stage：コース
        """
        self.hit_wall = False
        self.rect.x += self.vx
        for i in self.rect.collidelistall(stage.solids):  # 横方向の押し戻し
            if self.vx > 0:
                self.rect.right = stage.solids[i].left
            elif self.vx < 0:
                self.rect.left = stage.solids[i].right
            self.hit_wall = True

        self.on_ground = False
        self.vy = min(self.vy+GRAVITY, MAX_FALL)
        self.rect.y += self.vy
        hits = self.rect.collidelistall(stage.solids)
        for i in hits:  # 縦方向の押し戻し
            if self.vy > 0:  # 落ちてきたとき：上に立つ
                self.rect.bottom = stage.solids[i].top
                self.on_ground = True
            else:  # 跳び上がったとき：頭をぶつける
                self.rect.top = stage.solids[i].bottom
        if hits:  # 地面のつなぎ目では2つに同時に当たるので，全部調べてから速度を0にする
            self.vy = 0

    def draw(self, screen: pg.Surface, scroll: int):
        """
        足もとの位置を合わせて，画像を画面に描く
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        x, y = self.rect.midbottom
        screen.blit(self.image, self.image.get_rect(midbottom=(x-scroll, y)))


class Player(Body):
    """
    主人公（限界4留大学生）に関するクラス
    """
    height = 90  # 画像を表示する高さ
    jump_power = 20  # ジャンプの強さ
    bounce_power = 14  # 敵を踏んだときに跳ね返る強さ
    spring_power = 27  # ジャンプ台で跳ぶ強さ

    def __init__(self, x: int, stage: Stage):
        """
        引数1 x：最初に立つ場所のx座標
        引数2 stage：コース
        """
        self.imgs = {  # 状態と画像の辞書（右向き）
            pose: load_image(f"player_{pose}", self.height)
            for pose in ("stand", "run", "jump", "miss")
        }
        super().__init__(self.imgs["stand"], (40, 88), (x, stage.get_ground_y(x)))
        self.speed = 5  # 走る速さ
        self.dire = +1  # 向き（右：+1／左：-1）
        self.step = 0  # 走った長さ（足を動かすのに使う）
        self.missed = False  # ミスしたか
        self.old_bottom = self.rect.bottom  # 1フレーム前の足もとのy座標

    def jump(self):
        """
        地面や足場に立っているときだけ，ジャンプする
        """
        if self.on_ground and not self.missed:
            self.vy = -self.jump_power
            self.on_ground = False
            play_sound("jump")

    def is_stomping(self, enemy: "Enemy") -> bool:
        """
        敵を上から踏んでいるかを判定する
        引数 enemy：ぶつかっている敵
        戻り値：踏んでいればTrue，横や下から当たっていればFalse
        """
        return self.old_bottom < self.rect.bottom and self.old_bottom <= enemy.rect.centery

    def miss(self):
        """
        ミスした状態にして，上に跳ね上げる
        """
        if not self.missed:
            self.missed = True
            self.vy = -self.jump_power
            self.image = self.imgs["miss"]
            play_sound("miss")

    def update(self, key_lst: list[bool], stage: Stage):
        """
        押下キーに応じて主人公を動かし，状態に合う画像に切り替える
        引数1 key_lst：押下キーの真理値リスト
        引数2 stage：コース
        """
        if self.missed:  # ミスしたあとは，地面をすり抜けて画面の下へ落ちる
            self.vy += GRAVITY
            self.rect.y += self.vy
            return

        self.old_bottom = self.rect.bottom
        self.vx = self.speed*(key_lst[pg.K_RIGHT]-key_lst[pg.K_LEFT])
        self.move(stage)
        self.rect.clamp_ip((0, -HEIGHT, stage.width, HEIGHT*3))  # コースの左右の端で止める
        if self.rect.top > HEIGHT:  # 穴に落ちた
            self.miss()
            return

        if self.vx != 0:
            self.dire = 1 if self.vx > 0 else -1
            self.step += 1
        if not self.on_ground:
            pose = "jump"
        elif self.vx != 0 and self.step//8 % 2 == 0:  # 8フレームごとに足を動かす
            pose = "run"
        else:
            pose = "stand"
        self.image = pg.transform.flip(self.imgs[pose], self.dire < 0, False)


class Enemy(Body):
    """
    敵の親クラス．このままでも，左へ歩いてくる敵として使える
    新しい敵は，このクラスを継承して，変えたい所だけを書き直す
    """
    can_stomp = True  # 踏んで倒せるか

    def __init__(self, name: str, midbottom: tuple[int, int]):
        """
        引数1 name：画像と声のファイル名（fig/name.png と sound/name_番号.mp3）
        引数2 midbottom：最初の足もとの座標
        """
        img = load_image(name)
        size = (img.get_width()-20, img.get_height()-10)  # 見た目より少し小さい当たり判定
        super().__init__(img, size, midbottom)
        self.name = name
        self.vx = -2
        self.active = False  # 画面に登場したか

    def update(self, stage: Stage, player: Player):
        """
        画面に入ったら声を出して動き始め，画面から大きく外れたら消える
        引数1 stage：コース
        引数2 player：主人公（追いかける敵などで使う）
        """
        if not self.active:
            if self.rect.left > stage.scroll+WIDTH:
                return
            self.active = True
            play_sound(self.name)
        self.act(stage, player)
        if self.rect.top > HEIGHT or self.rect.right < stage.scroll-WIDTH:
            self.kill()  # 穴に落ちた敵と，はるか後ろの敵は消す

    def act(self, stage: Stage, player: Player):
        """
        1フレームぶんの動き．親クラスでは，歩いて，壁にぶつかったら向きを変える
        引数1 stage：コース
        引数2 player：主人公
        """
        self.move(stage)
        if self.hit_wall:
            self.vx *= -1

    def stomped(self, player: Player, status: Status):
        """
        踏まれたときの動き
        引数1 player：主人公
        引数2 status：残り時間，コイン，単位
        """
        play_sound("stomp")
        self.kill()

    def touched(self, player: Player, status: Status):
        """
        踏まれずにぶつかったときの動き
        引数1 player：主人公
        引数2 status：残り時間，コイン，単位
        """
        player.miss()


class Item(pg.sprite.Sprite):
    """
    アイテムの親クラス
    新しいアイテムは，このクラスを継承して，takenに効果を書く
    """
    def __init__(self, name: str, center: tuple[int, int]):
        """
        引数1 name：画像ファイル名（fig/name.png）
        引数2 center：中心座標
        """
        super().__init__()
        self.image = load_image(name)
        self.rect = self.image.get_rect(center=center)

    def taken(self, player: Player, status: Status):
        """
        主人公に取られたときの動き．「ゲッツ！！」と言って消える
        引数1 player：主人公
        引数2 status：残り時間，コイン，単位
        """
        play_sound("item")
        self.kill()

    def draw(self, screen: pg.Surface, scroll: int):
        """
        画面に入っているときだけ描く
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        if scroll-100 < self.rect.centerx < scroll+WIDTH+100:
            screen.blit(self.image, self.rect.move(-scroll, 0))


class Coin(Item):
    """
    コインに関するクラス
    """
    def __init__(self, center: tuple[int, int]):
        """
        引数 center：中心座標
        """
        super().__init__("coin", center)

    def taken(self, player: Player, status: Status):
        """
        コインを1枚増やす
        引数1 player：主人公
        引数2 status：残り時間，コイン，単位
        """
        play_sound("coin")
        status.add_coin(1)
        self.kill()


class Credit(Item):
    """
    落ちている単位に関するクラス
    """
    def __init__(self, center: tuple[int, int]):
        """
        引数 center：中心座標
        """
        super().__init__("credit", center)

    def taken(self, player: Player, status: Status):
        """
        単位を1つ増やす
        引数1 player：主人公
        引数2 status：残り時間，コイン，単位
        """
        play_sound("credit")
        status.credit += 1
        self.kill()


# ============================================================
# 敵キャラ
# ============================================================
class Gokiburi(Enemy):
    """
    ゴキブリに関するクラス：地面を高速で走る
    """
    def __init__(self, midbottom: tuple[int, int]):
        """
        引数 midbottom：最初の足もとの座標
        """
        super().__init__("gokiburi", midbottom)
        self.vx = -7


class Hachi(Enemy):
    """
    蜂に関するクラス：波のように上下しながら飛んでくる
    """
    def __init__(self, midbottom: tuple[int, int]):
        """
        引数 midbottom：波の中心の座標
        """
        super().__init__("hachi", midbottom)
        self.base_y = midbottom[1]
        self.tmr = 0

    def act(self, stage: Stage, player: Player):
        """
        左へ飛びながら，サインカーブで上下する
        引数1 stage：コース
        引数2 player：主人公
        """
        self.tmr += 1
        self.rect.x -= 3
        self.rect.bottom = self.base_y + round(60*math.sin(self.tmr/16))


class Kumo(Enemy):
    """
    蜘蛛に関するクラス：糸にぶら下がって上下する
    """
    def __init__(self, midbottom: tuple[int, int]):
        """
        引数 midbottom：いちばん下に降りたときの足もとの座標
        """
        super().__init__("kumo", (midbottom[0], midbottom[1]-250))
        self.low_y = midbottom[1]
        self.tmr = 0

    def act(self, stage: Stage, player: Player):
        """
        地面のすぐ上と，主人公が下を通れる高さの間を行き来する
        引数1 stage：コース
        引数2 player：主人公
        """
        self.tmr += 1
        self.rect.bottom = self.low_y - 130 - round(120*math.cos(self.tmr/22))

    def draw(self, screen: pg.Surface, scroll: int):
        """
        糸と蜘蛛を描く
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        x = self.rect.centerx - scroll
        pg.draw.line(screen, (118, 118, 118), (x, 56), (x, self.rect.top), 3)
        super().draw(screen, scroll)


class Kuma(Enemy):
    """
    熊に関するクラス：踏んでも倒せない．決まった範囲をゆっくり歩く
    """
    can_stomp = False

    def __init__(self, midbottom: tuple[int, int]):
        """
        引数 midbottom：最初の足もとの座標
        """
        super().__init__("kuma", midbottom)
        self.vx = -1
        self.home_x = midbottom[0]

    def act(self, stage: Stage, player: Player):
        """
        最初の場所から左右150の範囲を往復する
        引数1 stage：コース
        引数2 player：主人公
        """
        self.move(stage)
        if self.rect.centerx < self.home_x-150:
            self.vx = 1
        elif self.rect.centerx > self.home_x+150:
            self.vx = -1
        self.image = pg.transform.flip(load_image(self.name), self.vx > 0, False)


class Shot(Enemy):
    """
    敵が飛ばす鎌と毒の玉に関するクラス
    """
    can_stomp = False

    def __init__(self, name: str, center: tuple[int, int], speed: tuple[int, int], gravity: int):
        """
        引数1 name：画像ファイル名
        引数2 center：飛び始める座標
        引数3 speed：横と縦の速度
        引数4 gravity：1フレームごとに増える落下速度（0ならまっすぐ飛ぶ）
        """
        super().__init__(name, center)
        self.rect.center = center
        self.vx, self.vy = speed
        self.gravity = gravity
        self.tmr = 0

    def act(self, stage: Stage, player: Player):
        """
        回りながら飛び，地面や壁に当たったら消える
        引数1 stage：コース
        引数2 player：主人公
        """
        self.tmr += 1
        self.vy += self.gravity
        self.rect.move_ip(self.vx, self.vy)
        self.image = pg.transform.rotate(load_image(self.name), self.tmr//5*90)
        if self.rect.collidelist(stage.solids) >= 0 or self.rect.right < stage.scroll:
            self.kill()


class Kamakiri(Enemy):
    """
    カマキリに関するクラス：その場から，鎌をまっすぐ飛ばす
    """
    interval = 90  # 鎌を飛ばす間隔（フレーム数）

    def __init__(self, midbottom: tuple[int, int]):
        """
        引数 midbottom：立つ場所の座標
        """
        super().__init__("kamakiri", midbottom)
        self.tmr = 0

    def act(self, stage: Stage, player: Player):
        """
        主人公のいる方を向いて，決まった間隔で鎌を飛ばす
        引数1 stage：コース
        引数2 player：主人公
        """
        self.tmr += 1
        dire = -1 if player.rect.centerx < self.rect.centerx else 1
        self.image = pg.transform.flip(load_image(self.name), dire > 0, False)
        if self.tmr % self.interval == 0:
            self.groups()[0].add(Shot("kama", self.rect.center, (5*dire, 0), 0))


class Hebi(Enemy):
    """
    ヘビに関するクラス：その場から，毒の玉を山なりに吐く
    """
    interval = 100  # 毒を吐く間隔（フレーム数）

    def __init__(self, midbottom: tuple[int, int]):
        """
        引数 midbottom：いる場所の座標
        """
        super().__init__("hebi", midbottom)
        self.tmr = 0

    def act(self, stage: Stage, player: Player):
        """
        主人公のいる方を向いて，決まった間隔で毒を吐く
        引数1 stage：コース
        引数2 player：主人公
        """
        self.tmr += 1
        dire = -1 if player.rect.centerx < self.rect.centerx else 1
        self.image = pg.transform.flip(load_image(self.name), dire > 0, False)
        if self.tmr % self.interval == 0:
            self.groups()[0].add(Shot("doku", self.rect.midtop, (6*dire, -14), 1))


ENEMY_CLASSES: dict[str, type[Enemy]] = {  # CHUNKSに書く名前と，敵のクラスの辞書
    "gokiburi": Gokiburi,
    "kamakiri": Kamakiri,
    "hachi": Hachi,
    "kumo": Kumo,
    "kuma": Kuma,
    "hebi": Hebi,
}


def make_enemies(stage: Stage) -> list[Enemy]:
    """
    コースに出てくる敵をすべて作る関数
    引数 stage：コース
    戻り値：敵のリスト
    """
    return [ENEMY_CLASSES[name]((x, y)) for name, x, y in stage.enemy_places]


# ============================================================
# 担当：メンバーC　アイテムと文字投げ
# ============================================================
def make_items(stage: Stage) -> list[Item]:
    """
    コインと単位以外のアイテムを，コースに並べる関数
    引数 stage：コース
    戻り値：アイテムのリスト
    """
    return []


# ============================================================
# 担当：守屋　ボスの教授
# ============================================================
def boss_battle(screen: pg.Surface):
    """
    教授室でのボス戦を行う関数（今は準備中の画面だけを出す）
    引数 screen：画面Surface
    """
    show_message(screen, "教授室に着いた！", "ボス戦は準備中です")


# ============================================================
# 担当：メンバーD　進行と演出（中間ポイント，再履修と退学，退学馬，結末）
# ============================================================
def quit_game():
    """
    ウィンドウを閉じて，プログラムを終了する関数
    """
    pg.quit()
    sys.exit()


def wait_space(screen: pg.Surface):
    """
    Spaceキーが押されるまで，今の画面のまま待つ関数
    引数 screen：画面Surface
    """
    clock = pg.time.Clock()
    pg.event.clear(pg.KEYDOWN)  # 前の場面で押されたキーは無視する
    while True:
        for event in pg.event.get():
            if event.type == pg.QUIT:
                quit_game()
            if event.type == pg.KEYDOWN and event.key == pg.K_SPACE:
                return
        pg.display.update()
        clock.tick(FPS)


def title_screen(screen: pg.Surface):
    """
    タイトル画面を表示する関数
    引数 screen：画面Surface
    """
    screen.fill(BLUE)
    draw_text(screen, "限界4留伝説", 96, (WIDTH//2, 210), WHITE)
    draw_text(screen, "卒論提出まで、あと4分。", 36, (WIDTH//2, 310), WHITE)
    draw_text(screen, "Space：履修登録（はじめる）", 32, (WIDTH//2, 450), WHITE)
    draw_text(screen, "← →：移動　　Space：ジャンプ　　P：休学（一時停止）", 24, (WIDTH//2, 540), WHITE)
    wait_space(screen)


def show_message(screen: pg.Surface, title: str, text: str):
    """
    ゲームオーバーなどのメッセージを，画面いっぱいに表示する関数
    引数1 screen：画面Surface
    引数2 title：大きく書く文字列
    引数3 text：その下に書く文字列
    """
    screen.fill(BLACK)
    draw_text(screen, title, 72, (WIDTH//2, 240), WHITE)
    draw_text(screen, text, 32, (WIDTH//2, 350), WHITE)
    draw_text(screen, "Space：タイトルに戻る", 24, (WIDTH//2, 500), WHITE)
    wait_space(screen)


def play_course(screen: pg.Surface) -> str:
    """
    正門から教授室までのコースを遊ぶ関数
    引数 screen：画面Surface
    戻り値：終わり方（"goal"：教授室に着いた／"credit"：単位が0になった／"time"：時間切れ）
    """
    stage = Stage()
    status = Status()
    player = Player(stage.start_x, stage)
    enemies = pg.sprite.Group(make_enemies(stage))
    items = pg.sprite.Group(make_items(stage))
    items.add(Coin(place) for place in stage.coin_places)
    items.add(Credit(place) for place in stage.credit_places)
    respawn_x = stage.start_x  # ミスしたときに再開する場所
    paused = False  # 一時停止中か

    clock = pg.time.Clock()
    while True:
        dt = clock.tick(FPS)/1000  # 前のフレームからの経過時間（秒）
        for event in pg.event.get():
            if event.type == pg.QUIT:
                quit_game()
            if event.type == pg.KEYDOWN and event.key == pg.K_p:
                paused = not paused
            if event.type == pg.KEYDOWN and event.key == pg.K_SPACE and not paused:
                player.jump()

        if not paused:
            player.update(pg.key.get_pressed(), stage)
            if player.missed:
                if player.rect.top > HEIGHT+300:  # 落ちきったら，単位を1つ減らす
                    status.credit -= 1
                    if status.credit <= 0:
                        return "credit"
                    stage.reset()
                    player = Player(respawn_x, stage)
                    stage.update(player)
                    enemies = pg.sprite.Group(make_enemies(stage))
            else:
                stage.update(player)
                if player.rect.centerx >= stage.check_x:  # 中間地点を通ったら，次からここで再開する
                    respawn_x = stage.check_x
                enemies.update(stage, player)
                for enemy in pg.sprite.spritecollide(player, enemies, False):
                    if player.missed:  # 同時に2体に当たっても，ミスは1回
                        break
                    if enemy.can_stomp and player.is_stomping(enemy):
                        enemy.stomped(player, status)
                        player.vy = -player.bounce_power
                    else:
                        enemy.touched(player, status)
                for item in pg.sprite.spritecollide(player, items, False):
                    item.taken(player, status)
                status.remain -= dt
                if status.remain <= 0:
                    return "time"
                if player.rect.centerx >= stage.goal_x and not player.missed:
                    return "goal"

        stage.draw(screen)
        for item in items:
            item.draw(screen, stage.scroll)
        for enemy in enemies:
            enemy.draw(screen, stage.scroll)
        player.draw(screen, stage.scroll)
        status.draw(screen)
        if paused:
            draw_text(screen, "休学", 96, (WIDTH//2, 260), BLUE)
            draw_text(screen, "P：復学", 32, (WIDTH//2, 350), BLUE)
        pg.display.update()


# ============================================================
# 全体の流れ
# ============================================================
def main():
    """
    タイトル，コース，ボス戦を順番に表示する関数
    """
    pg.display.set_caption("限界4留伝説")
    screen = pg.display.set_mode((WIDTH, HEIGHT))
    while True:
        title_screen(screen)
        result = play_course(screen)
        if result == "goal":
            boss_battle(screen)
        elif result == "time":
            show_message(screen, "17:00になりました", "卒論は受け付けてもらえなかった")
        else:
            show_message(screen, "単位が0になりました", "もう後がない")


if __name__ == "__main__":
    pg.init()
    main()
