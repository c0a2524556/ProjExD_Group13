import functools
import glob
import os
import random
import sys
import pygame as pg


WIDTH = 1100  # ゲームウィンドウの幅
HEIGHT = 650  # ゲームウィンドウの高さ
FPS = 50  # 1秒あたりのフレーム数
TILE = 40  # 地図の1文字ぶんの大きさ
ROWS = 16  # 地図の行数
MAP_TOP = HEIGHT - ROWS*TILE  # 地図の1行目の上端のy座標
GRAVITY = 1  # 1フレームごとに増える落下速度
MAX_FALL = 18  # 落下速度の上限
FLOOR_MERCY = 10  # 足場の上面をこの長さまで通り過ぎても，乗れたことにする
COLOR_TIME = 3*FPS  # 足場の色が変わるまでのフレーム数
WARN_TIME = 1*FPS  # 次の色を予告するフレーム数（この間は，今の色でも次の色でも乗れる）
STAGE_NAMES = {1: "正門", 2: "図書館", 3: "講義棟"}

WHITE = (255, 255, 255)
BLACK = (16, 14, 26)
GRAY = (150, 150, 165)
GREEN = (50, 176, 96)
COLORS = [(226, 60, 70), (50, 110, 230)]  # 体と足場の色
COLOR_NAMES = ["赤", "青"]
JUMP_KEYS = [pg.K_SPACE, pg.K_UP]  # ジャンプのキー（どちらでも跳べる）
COLOR_KEYS = [pg.K_f, pg.K_DOWN]  # 体の色を切り替えるキー（どちらでも切り替わる）

os.chdir(os.path.dirname(os.path.abspath(__file__)))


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


def tint_image(img: pg.Surface, color: tuple[int, int, int]) -> pg.Surface:
    """
    画像の明るさを残したまま，1つの色に染める関数
    引数1 img：元の画像Surface
    引数2 color：染める色
    戻り値：染めた画像Surface
    """
    new_img = pg.transform.grayscale(img)
    new_img.fill((*color, 255), special_flags=pg.BLEND_RGBA_MULT)
    new_img.fill([value//4 for value in color], special_flags=pg.BLEND_RGB_ADD)
    return new_img


def get_rainbow(step: int, value: int = 100) -> pg.Color:
    """
    虹色の中から1色を選ぶ関数．飾りだけに使い，足場の色には使わない
    引数1 step：虹の中の位置（360で一周する）
    引数2 value：明るさ（0から100）
    戻り値：色
    """
    color = pg.Color("black")
    color.hsva = (step % 360, 80, value, 100)
    return color


@functools.lru_cache(maxsize=None)
def load_font(size: int) -> pg.font.Font:
    """
    日本語フォントを読み込む関数
    引数 size：文字の大きさ
    戻り値：フォント
    """
    return pg.font.Font("font/NotoSansJP-Bold.ttf", size)


def draw_text(screen: pg.Surface, text: str, size: int, center: tuple[int, int],
              color: tuple[int, int, int] = WHITE):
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
    効果音を鳴らす関数．複数あるときはランダムに1つ選ぶ
    ファイルがまだないときは何もしないので，録音の前でもゲームは動く
    引数 name：番号と拡張子を除いた音声ファイル名
    """
    sounds = load_sounds(name)
    if sounds:
        random.choice(sounds).play()


# ============================================================
# 画面に置くものの親クラス
# ============================================================
class Part(pg.sprite.Sprite):
    """
    地図に置くもの（床，敵，アイテム，出口など）すべての親クラス
    新しいものを作るときは，このクラスか子クラスを継承し，PARTSに地図の文字を登録する
    """
    depth = 3  # 描く順番．小さいほど奥（壁1，床2，出口3，アイテム4，敵5，ひよこ6，主人公7，バス8）
    early = False  # 主人公より先に動かすか（主人公を乗せて動くものはTrueにする）
    joined = False  # 地図で同じ文字が横に並んだとき，つなげて1つにするか

    def __init__(self, cell: pg.Rect):
        """
        引数 cell：地図での場所（joinedがTrueなら，横につながった長さになる）
        """
        super().__init__()
        self.image = pg.Surface(cell.size, pg.SRCALPHA)
        self.rect = cell.copy()

    def update(self, game: "Game"):
        """
        1フレームぶんの動き．動かすものは，子クラスで書き直す
        引数 game：ステージの状態
        """

    def draw(self, screen: pg.Surface, scroll: int):
        """
        足もとの位置を合わせて，画面に入っているときだけ描く
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        x, y = self.rect.midbottom
        rect = self.image.get_rect(midbottom=(x-scroll, y))
        if rect.right > 0 and rect.left < WIDTH:
            screen.blit(self.image, rect)

    def get_seat(self) -> tuple[int, int]:
        """
        乗り物として使うときに，主人公の足もとが来る場所を返す
        戻り値：座標（親クラスでは，上の辺の真ん中）
        """
        return self.rect.midtop


# ============================================================
# 床
# ============================================================
class Floor(Part):
    """
    いつでも乗れる灰色の床．上から落ちてきたときだけ乗れて，下からは通り抜ける
    """
    depth = 2
    early = True
    joined = True

    def __init__(self, cell: pg.Rect):
        """
        引数 cell：地図での場所
        """
        super().__init__(cell)
        self.rect.height = 16
        self.dx, self.dy = 0, 0  # このフレームで動いた量（乗っているものも一緒に動く）

    def can_stand(self, body: "Body") -> bool:
        """
        乗れるかを判定する
        引数 body：乗ろうとしているもの（主人公や敵）
        戻り値：乗れるならTrue
        """
        return True

    def draw(self, screen: pg.Surface, scroll: int):
        """
        灰色の板を描く
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        pg.draw.rect(screen, GRAY, self.rect.move(-scroll, 0), border_radius=5)


class ColorFloor(Floor):
    """
    時間で色が変わる床．体が同じ色のときだけ乗れる
    """
    def __init__(self, cell: pg.Rect, color: int):
        """
        引数1 cell：地図での場所
        引数2 color：最初の色の番号（COLORSの何番目か）
        """
        super().__init__(cell)
        self.color = color
        self.timer = COLOR_TIME  # 次に色が変わるまでのフレーム数

    def get_next_color(self) -> int:
        """
        次の色の番号を調べる
        戻り値：色の番号
        """
        return (self.color+1) % len(COLORS)

    def is_warning(self) -> bool:
        """
        もうすぐ色が変わるかを判定する
        戻り値：次の色を予告している間はTrue
        """
        return self.timer <= WARN_TIME

    def can_stand(self, body: "Body") -> bool:
        """
        体が床と同じ色なら乗れる．予告の間は，次の色でも乗れる
        引数 body：乗ろうとしているもの
        戻り値：乗れるならTrue
        """
        if self.is_warning() and body.color == self.get_next_color():
            return True
        return body.color == self.color

    def update(self, game: "Game"):
        """
        時間が来たら，次の色に変える
        引数 game：ステージの状態
        """
        self.timer -= 1
        if self.timer <= 0:
            self.color = self.get_next_color()
            self.timer = COLOR_TIME

    def draw(self, screen: pg.Surface, scroll: int):
        """
        今の色の板を描く．予告の間は，縁に次の色を付ける
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        rect = self.rect.move(-scroll, 0)
        pg.draw.rect(screen, COLORS[self.color], rect, border_radius=5)
        if self.is_warning():
            pg.draw.rect(screen, WHITE, rect.inflate(12, 12), border_radius=9, width=2)
            pg.draw.rect(screen, COLORS[self.get_next_color()], rect.inflate(8, 8), 5, 8)


# ============================================================
# 重力で動くもの（主人公と敵）
# ============================================================
class Body(Part):
    """
    重力を受けて動くものの親クラス
    """
    def __init__(self, cell: pg.Rect, image: pg.Surface, size: tuple[int, int]):
        """
        引数1 cell：地図での場所
        引数2 image：画像Surface
        引数3 size：当たり判定の大きさ（画像の大きさとは別に決められる）
        """
        super().__init__(cell)
        self.image = image
        self.rect = pg.Rect((0, 0), size)
        self.rect.midbottom = cell.midbottom
        self.vx, self.vy = 0, 0
        self.color: int | None = None  # 体の色の番号（色のない敵は，色の足場をすり抜ける）
        self.on_ground = False  # 地面や床に立っているか
        self.hit_wall = False  # 横の壁にぶつかったか
        self.floor: Floor | None = None  # 今乗っている床

    def move(self, game: "Game"):
        """
        速度のぶんだけ動かす．地面にはぶつかり，床には上から乗る
        引数 game：ステージの状態
        """
        step = self.vx
        if self.floor is not None and self.floor.alive() and self.floor.can_stand(self):
            step += self.floor.dx  # 乗っている床と一緒に動く
            self.rect.bottom = self.floor.rect.top

        self.hit_wall = False
        self.rect.x += step
        for i in self.rect.collidelistall(game.walls):  # 横方向の押し戻し
            if step > 0:
                self.rect.right = game.walls[i].left
            elif step < 0:
                self.rect.left = game.walls[i].right
            self.hit_wall = True

        old_bottom = self.rect.bottom
        self.on_ground = False
        self.floor = None
        self.vy = min(self.vy+GRAVITY, MAX_FALL)
        self.rect.y += self.vy
        hits = self.rect.collidelistall(game.walls)
        for i in hits:  # 縦方向の押し戻し
            if self.vy > 0:  # 落ちてきたとき：上に立つ
                self.rect.bottom = game.walls[i].top
                self.on_ground = True
            else:  # 跳び上がったとき：頭をぶつける
                self.rect.top = game.walls[i].bottom
        if hits:  # 地面のつなぎ目では2つに同時に当たるので，全部調べてから速度を0にする
            self.vy = 0

        if self.vy > 0:
            for floor in pg.sprite.spritecollide(self, game.floors, False):
                if old_bottom <= floor.rect.top+FLOOR_MERCY and floor.can_stand(self):
                    self.rect.bottom = floor.rect.top
                    self.vy = 0
                    self.on_ground = True
                    self.floor = floor
                    break


class Player(Body):
    """
    主人公（ゲーミングこうかとん）に関するクラス
    """
    depth = 7
    speed = 5  # 走る速さ
    jump_power = 18  # ジャンプの強さ
    bounce_power = 13  # 敵を踏んだときに跳ね返る強さ

    def __init__(self, cell: pg.Rect):
        """
        引数 cell：地図での場所
        """
        self.imgs: dict[tuple[str, int, int], pg.Surface] = {}  # （状態，色，向き）と画像の辞書
        for pose, name in (("stand", "0"), ("run", "5"), ("jump", "3"), ("miss", "8")):
            for color, rgb in enumerate(COLORS):
                img = tint_image(load_image(name), rgb)  # 元の画像は左向き
                self.imgs[pose, color, -1] = img
                self.imgs[pose, color, +1] = pg.transform.flip(img, True, False)
        super().__init__(cell, self.imgs["stand", 0, +1], (32, 60))
        self.color = 0
        self.dire = +1  # 向き（右：+1／左：-1）
        self.step = 0  # 走った長さ（足を動かすのに使う）
        self.old_bottom = self.rect.bottom  # 1フレーム前の足もとのy座標
        self.safe_time = 0  # 敵に当たっても平気な，残りフレーム数
        self.missed = False  # ミスしたか
        self.hidden = False  # 壁に隠れているか
        self.ride: Part | None = None  # 乗っている乗り物

    def change_color(self):
        """
        体の色を，もう1つの色に切り替える
        """
        if not self.missed:
            self.color = (self.color+1) % len(COLORS)
            play_sound("color")

    def jump(self):
        """
        立っているときだけジャンプする．乗り物に乗っているときは，跳んで降りる
        """
        if self.missed:
            return
        if self.ride is not None:
            self.get_off()
        elif self.on_ground:
            self.vy = -self.jump_power
            self.floor = None
            play_sound("jump")

    def ride_on(self, vehicle: Part):
        """
        乗り物に乗る．乗っている間は，乗り物のget_seatの場所に座る
        引数 vehicle：乗り物
        """
        self.ride = vehicle
        self.vy = 0
        self.floor = None

    def get_off(self):
        """
        乗り物から跳んで降りる．降りた直後は，敵に当たっても平気
        """
        self.ride = None
        self.vy = -self.jump_power
        self.safe_time = max(self.safe_time, FPS//2)

    def miss(self):
        """
        ミスした状態にして，上に跳ね上げる
        """
        if not self.missed:
            self.missed = True
            self.ride = None
            self.vy = -self.jump_power
            play_sound("miss")

    def is_stomping(self, enemy: "Enemy") -> bool:
        """
        敵を上から踏んでいるかを判定する
        引数 enemy：ぶつかっている敵
        戻り値：踏んでいればTrue，横や下から当たっていればFalse
        """
        return self.old_bottom < self.rect.bottom and self.old_bottom <= enemy.rect.centery

    def update(self, game: "Game"):
        """
        押下キーに応じて動き，状態に合う画像に切り替える
        引数 game：ステージの状態
        """
        self.old_bottom = self.rect.bottom
        self.safe_time = max(0, self.safe_time-1)
        if self.missed:  # ミスしたあとは，地面をすり抜けて画面の下へ落ちる
            self.vy += GRAVITY
            self.rect.y += self.vy
            self.image = self.imgs["miss", self.color, self.dire]
            if self.vy > 0 and self.rect.top > HEIGHT+200:
                game.finish("miss")
            return

        self.vx = self.speed*(game.keys[pg.K_RIGHT]-game.keys[pg.K_LEFT])
        if self.vx != 0:
            self.dire = 1 if self.vx > 0 else -1
        if self.ride is not None:
            self.rect.midbottom = self.ride.get_seat()
            self.image = self.imgs["stand", self.color, self.dire]
            return

        self.move(game)
        self.rect.clamp_ip((0, -HEIGHT, game.width, HEIGHT*3))  # ステージの左右の端で止める
        if self.rect.top > HEIGHT:  # 穴に落ちた
            self.miss()
            return

        self.step = self.step+1 if self.vx != 0 else 0
        if not self.on_ground:
            pose = "jump"
        elif self.step//8 % 2 == 1:  # 8フレームごとに足を動かす
            pose = "run"
        else:
            pose = "stand"
        self.image = self.imgs[pose, self.color, self.dire]

    def draw(self, screen: pg.Surface, scroll: int):
        """
        体のまわりを光らせて描く．敵に当たった直後は半透明にする
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        if self.hidden:
            draw_hidden(screen, self, scroll)
            return
        glow = load_glow(self.color)
        screen.blit(glow, glow.get_rect(center=self.rect.move(-scroll, 0).center))
        self.image.set_alpha(130 if self.safe_time > 0 else 255)
        super().draw(screen, scroll)


@functools.lru_cache(maxsize=None)
def load_glow(color: int) -> pg.Surface:
    """
    体のまわりの，ぼんやりした光の画像を作る関数
    引数 color：色の番号
    戻り値：画像Surface
    """
    img = pg.Surface((180, 180), pg.SRCALPHA)
    for r in range(90, 0, -3):
        pg.draw.circle(img, (*COLORS[color], 90-r), (90, 90), r)
    return img


class Enemy(Body):
    """
    敵の親クラス．このままでも，左へ歩いてくる敵として使える
    新しい敵は，このクラスを継承して，変えたい所だけを書き直す
    """
    depth = 5

    def __init__(self, cell: pg.Rect, name: str):
        """
        引数1 cell：地図での場所
        引数2 name：画像ファイル名（fig/name.png）
        """
        img = load_image(name)
        size = (img.get_width()-12, img.get_height()-6)  # 見た目より少し小さい当たり判定
        super().__init__(cell, img, size)
        self.vx = -2
        self.active = False  # 画面に登場したか

    def update(self, game: "Game"):
        """
        画面に入ったら動き始め，穴に落ちたら消える
        引数 game：ステージの状態
        """
        if not self.active and self.rect.left < game.scroll+WIDTH:
            self.active = True
        if self.active:
            self.act(game)
        if self.rect.top > HEIGHT:
            self.kill()

    def act(self, game: "Game"):
        """
        1フレームぶんの動き．親クラスでは，歩いて，壁にぶつかったら向きを変える
        引数 game：ステージの状態
        """
        self.move(game)
        if self.hit_wall:
            self.vx *= -1

    def stomped(self, game: "Game"):
        """
        上から踏まれたときの動き．主人公を跳ね返して消える
        引数 game：ステージの状態
        """
        game.player.vy = -game.player.bounce_power
        play_sound("stomp")
        self.kill()

    def touched(self, game: "Game"):
        """
        踏まれずにぶつかったときの動き
        引数 game：ステージの状態
        """
        game.hit_player()


class Shiitake(Enemy):
    """
    シイタケに関するクラス：ゆっくり歩き，踏まれると干しシイタケになる
    """
    def __init__(self, cell: pg.Rect):
        """
        引数 cell：地図での場所
        """
        super().__init__(cell, "shiitake")
        self.dry_time = 0  # 干しシイタケになってから，消えるまでのフレーム数

    def act(self, game: "Game"):
        """
        歩く．干しシイタケになったあとは，少し待って消える
        引数 game：ステージの状態
        """
        if self.dry_time == 0:
            super().act(game)
            return
        self.dry_time -= 1
        if self.dry_time == 0:
            self.kill()

    def stomped(self, game: "Game"):
        """
        ぺちゃんこの干しシイタケになる
        引数 game：ステージの状態
        """
        game.player.vy = -game.player.bounce_power
        play_sound("stomp")
        self.dry_time = FPS//2
        self.image = load_image("shiitake_dry")
        game.enemies.remove(self)  # もう当たらないようにする


# ============================================================
# アイテムと出口
# ============================================================
class Item(Part):
    """
    アイテムの親クラス．新しいアイテムは，このクラスを継承して，takenに効果を書く
    """
    depth = 4

    def taken(self, game: "Game"):
        """
        主人公に取られたときの動き
        引数 game：ステージの状態
        """
        self.kill()


class Goal(Part):
    """
    出口に関するクラス
    """
    def __init__(self, cell: pg.Rect):
        """
        引数 cell：地図での場所
        """
        super().__init__(cell)
        self.rect = pg.Rect(0, 0, 72, 112)
        self.rect.midbottom = cell.midbottom
        self.opened = False  # 開いているか

    def is_open(self, game: "Game") -> bool:
        """
        出口が開いているかを判定する
        引数 game：ステージの状態
        戻り値：開いていればTrue
        """
        return is_exit_open(game)

    def update(self, game: "Game"):
        """
        主人公が触れたとき，開いていればクリアにする
        引数 game：ステージの状態
        """
        self.opened = self.is_open(game)
        player = game.player
        if player.missed or player.ride is not None or not self.rect.colliderect(player.rect):
            return
        if self.opened:
            game.finish("clear")
        else:
            on_exit_closed(game)

    def draw(self, screen: pg.Surface, scroll: int):
        """
        扉を描く．開いているときは明るくする
        引数1 screen：画面Surface
        引数2 scroll：スクロール量
        """
        rect = self.rect.move(-scroll, 0)
        pg.draw.rect(screen, WHITE if self.opened else (70, 68, 90), rect, border_radius=8)
        pg.draw.rect(screen, GREEN if self.opened else GRAY, rect, 6, 8)
        draw_text(screen, "出口", 22, (rect.centerx, rect.top-20))


# ============================================================
# 地図の文字と，置くものの対応
# ============================================================
# 地図の文字：（クラス，cell以外の引数の辞書）
# 「#」は地面，「P」は主人公，「.」は何もない場所．登録していない文字は無視する
# 各担当は，自分の区切りの中で PARTS["文字"] = （クラス, {引数}） のように書き足す
PARTS: dict[str, tuple[type[Part], dict]] = {
    "-": (Floor, {}),
    "r": (ColorFloor, {"color": 0}),
    "b": (ColorFloor, {"color": 1}),
    "s": (Shiitake, {}),
    "G": (Goal, {}),
}


# ============================================================
# 担当1　複雑な色の足場（動く，順番に変わる，乗ると消える）
# ============================================================
# ColorFloorを継承して作る．動かすときは，動いた量をself.dxとself.dyに入れると，
# 乗っている主人公も一緒に動く．乗られているかは，game.player.floor is self で分かる


# ============================================================
# 担当2　卵とひよこ（行列，身代わり，3匹で開く出口，重さの仕掛け）
# ============================================================
# 本番の地図には，卵の場所に「e」を書いてある
def setup_chicks(game: "Game"):
    """
    ステージの始めに1回だけ呼ばれる関数．ひよこの行列などを用意する
    引数 game：ステージの状態
    """


def hit_player(game: "Game"):
    """
    主人公が敵に当たったときに呼ばれる関数（今は，すぐミスになる）
    引数 game：ステージの状態
    """
    game.player.miss()


def is_exit_open(game: "Game") -> bool:
    """
    出口が開いているかを判定する関数（今は，いつでも開いている）
    引数 game：ステージの状態
    戻り値：開いていればTrue
    """
    return True


def on_exit_closed(game: "Game"):
    """
    閉じている出口に，主人公が触れている間に呼ばれる関数
    引数 game：ステージの状態
    """


# ============================================================
# 担当3　ワールドマップ
# ============================================================
def select_stage(screen: pg.Surface, progress: "Progress") -> int:
    """
    遊ぶステージを選ぶ関数（今は，まだクリアしていないステージを1から順に選ぶ）
    引数1 screen：画面Surface
    引数2 progress：クリアの記録
    戻り値：ステージの番号
    """
    number = min(set(STAGE_NAMES) - progress.cleared)
    show_message(screen, f"ステージ{number}　{STAGE_NAMES[number]}", [], "Space：始める")
    return number


# ============================================================
# 担当4　馬の銅像と，壁に隠れる場面
# ============================================================
# 馬はEnemyを継承して作る．踏まれたら，stompedの中で game.player.ride_on(self) と書くと乗る
# 退学にするときは game.finish("expelled") と書く
def is_hidden(game: "Game") -> bool:
    """
    主人公が壁に隠れているかを判定する関数（今は，いつも隠れていない）
    引数 game：ステージの状態
    戻り値：隠れていればTrue
    """
    return False


def draw_hidden(screen: pg.Surface, player: Player, scroll: int):
    """
    隠れている主人公を描く関数（今は，何も描かない）
    引数1 screen：画面Surface
    引数2 player：主人公
    引数3 scroll：スクロール量
    """


# ============================================================
# 担当5　スクールバスと，物語の画面
# ============================================================
# バスはPartを継承し，earlyをTrueにする．game.player.ride_on(self) で乗せ，get_off() で降ろす
def show_opening(screen: pg.Surface):
    """
    オープニングを表示する関数
    引数 screen：画面Surface
    """
    show_message(screen, "ある朝…", [
        "ゲームばかりしていたこうかとん。",
        "目を覚ますと、体がゲーミングに光っていた！",
        "しかも、いつもの大学までゲーミングの世界に！？",
        "元の体に戻るため、こうかとんはゲーミングの世界のクリアを目指す！",
    ], "Space：進む")


def show_clear(screen: pg.Surface):
    """
    全ステージをクリアしたときの結末を表示する関数
    引数 screen：画面Surface
    """
    show_message(screen, "クリア！", ["こうかとんは、元の体に戻った。"], "Space：タイトルに戻る")


def show_expelled(screen: pg.Surface):
    """
    退学になったときの結末を表示する関数
    引数 screen：画面Surface
    """
    show_message(screen, "退学", ["馬に乗ってしまった。"], "Space：タイトルに戻る")


# ============================================================
# ゲームの状態
# ============================================================
class Progress:
    """
    クリアしたステージの記録に関するクラス
    """
    def __init__(self):
        """
        何もクリアしていない状態にする
        """
        self.cleared: set[int] = set()

    def is_unlocked(self, number: int) -> bool:
        """
        ステージを遊べるかを判定する．3だけは，1と2をクリアすると遊べる
        引数 number：ステージの番号
        戻り値：遊べるならTrue
        """
        return number != 3 or {1, 2} <= self.cleared

    def is_finished(self) -> bool:
        """
        全部のステージをクリアしたかを判定する
        戻り値：クリアしていればTrue
        """
        return self.cleared == set(STAGE_NAMES)


class Game:
    """
    1ステージぶんの状態（地図，置いてあるもの，スクロール）に関するクラス
    """
    def __init__(self, name: str):
        """
        地図のファイルを読み込んで，ステージを作る
        引数 name：拡張子を除いた地図のファイル名（stage/name.txt）
        """
        self.name = name
        self.walls: list[pg.Rect] = []  # 地面と壁
        self.parts = pg.sprite.Group()  # 主人公以外の，置いてあるものすべて
        self.floors = pg.sprite.Group()  # 床
        self.enemies = pg.sprite.Group()  # 敵
        self.items = pg.sprite.Group()  # アイテム
        self.keys = pg.key.get_pressed()  # 押下キーの真理値リスト
        self.time = 0  # 始まってからのフレーム数
        self.scroll = 0  # 画面の左端が，ステージのどこにあるか
        self.result = ""  # 終わり方（空文字列の間は続いている）
        with open(f"stage/{name}.txt", encoding="utf-8") as file:
            self.load_map(file.read().splitlines())
        setup_chicks(self)

    def load_map(self, lines: list[str]):
        """
        地図の文字を読んで，地面や床や敵を置く
        引数 lines：地図の各行の文字列
        """
        self.width = max(len(line) for line in lines)*TILE  # ステージ全体の幅
        for row, line in enumerate(lines):
            col = 0
            while col < len(line):
                char = line[col]
                num = 1  # つなげる文字の数
                if char == "#" or char in PARTS and PARTS[char][0].joined:
                    while line[col+num:col+num+1] == char:
                        num += 1
                cell = pg.Rect(col*TILE, MAP_TOP+row*TILE, num*TILE, TILE)
                if char == "#":
                    self.walls.append(cell)
                elif char == "P":
                    self.player = Player(cell)
                elif char in PARTS:
                    part_class, options = PARTS[char]
                    self.add(part_class(cell, **options))
                col += num

    def add(self, part: Part):
        """
        ステージにものを1つ追加する
        引数 part：追加するもの
        """
        self.parts.add(part)
        for part_class, group in (
            (Floor, self.floors), (Enemy, self.enemies), (Item, self.items),
        ):
            if isinstance(part, part_class):
                group.add(part)

    def hit_player(self):
        """
        主人公が敵に当たったことを伝える
        """
        hit_player(self)

    def is_hidden(self) -> bool:
        """
        主人公が壁に隠れているかを判定する
        戻り値：隠れていればTrue
        """
        return is_hidden(self)

    def finish(self, result: str):
        """
        ステージを終わらせる．先に決まった終わり方を優先する
        引数 result：終わり方（"clear"：クリア／"miss"：ミス／"expelled"：退学）
        """
        if self.result == "":
            self.result = result

    def update(self):
        """
        全部のものを1フレームぶん動かし，当たり判定をする
        """
        self.time += 1
        parts = self.parts.sprites()
        for part in parts:
            if part.early:
                part.update(self)
        self.player.update(self)
        self.player.hidden = not self.player.missed and self.is_hidden()
        for part in parts:
            if not part.early:
                part.update(self)
        if not self.player.missed:
            self.check_hits()
            self.scroll = self.player.rect.centerx - WIDTH//3  # 主人公が左から3分の1に来る
            self.scroll = max(0, min(self.scroll, self.width-WIDTH))

    def check_hits(self):
        """
        主人公と，アイテムや敵との当たり判定をする
        """
        for item in pg.sprite.spritecollide(self.player, self.items, False):
            item.taken(self)
        for enemy in pg.sprite.spritecollide(self.player, self.enemies, False):
            if self.player.missed or self.player.ride is not None:  # 乗り物の上では無敵
                break
            if self.player.is_stomping(enemy):
                enemy.stomped(self)
                break
            if self.player.safe_time == 0:
                enemy.touched(self)

    def draw(self, screen: pg.Surface):
        """
        奥にあるものから順番に，全部を描く
        引数 screen：画面Surface
        """
        self.draw_background(screen)
        for part in sorted([*self.parts, self.player], key=lambda part: part.depth):
            part.draw(screen, self.scroll)
        self.draw_info(screen)

    def draw_background(self, screen: pg.Surface):
        """
        夜空，窓が虹色に光る校舎，地面を描く
        引数 screen：画面Surface
        """
        screen.fill((24, 22, 40))
        far = self.scroll*3//10  # 遠くの校舎は，ゆっくり動かして奥行きを出す
        for i in range(far//260, (far+WIDTH)//260+1):
            high = 240 + i*70 % 130  # 校舎ごとに高さを変える
            left, top = i*260-far, HEIGHT-120-high
            pg.draw.rect(screen, (36, 33, 58), (left, top, 210, high+120))
            for j in range(9):  # 窓
                window = get_rainbow(i*70 + j*40 + self.time, 55)
                pg.draw.rect(screen, window, (left+24+j % 3*62, top+28+j//3*62, 38, 34))

        for wall in self.walls:
            rect = wall.move(-self.scroll, 0)
            if rect.right > 0 and rect.left < WIDTH:
                pg.draw.rect(screen, (58, 54, 86), rect)
        for wall in self.walls:
            for x in range(wall.left, wall.right, TILE):
                left = x-self.scroll
                if -TILE < left < WIDTH and not self.is_wall(x+TILE//2, wall.top-TILE//2):
                    line = get_rainbow(x//TILE*20 - self.time*2)  # 地面の縁の色
                    pg.draw.rect(screen, line, (left, wall.top, TILE, 5))

    def is_wall(self, x: int, y: int) -> bool:
        """
        指定した場所が，地面や壁の中かを調べる
        引数1 x：ステージでのx座標
        引数2 y：y座標
        戻り値：地面や壁の中ならTrue
        """
        return any(wall.collidepoint(x, y) for wall in self.walls)

    def draw_info(self, screen: pg.Surface):
        """
        画面の上に，体の色とステージの名前を表示する
        引数 screen：画面Surface
        """
        pg.draw.rect(screen, BLACK, (0, 0, WIDTH, 48))
        draw_text(screen, "体の色", 20, (56, 24))
        for i, rgb in enumerate(COLORS):  # 今の色の丸だけ，白い輪で囲む
            center = (124+i*48, 24)
            pg.draw.circle(screen, rgb, center, 14)
            if i == self.player.color:
                pg.draw.circle(screen, WHITE, center, 19, 3)
        draw_text(screen, f"{COLOR_NAMES[self.player.color]}　Fで切り替え", 20, (290, 24))
        if self.name.isdecimal():
            draw_text(screen, f"ステージ{self.name}　{STAGE_NAMES[int(self.name)]}", 20, (980, 24))


# ============================================================
# 画面と全体の流れ
# ============================================================
def quit_game():
    """
    ウィンドウを閉じて，プログラムを終了する関数
    """
    pg.quit()
    sys.exit()


def is_space_pressed() -> bool:
    """
    たまっている入力を調べて，Spaceキーが押されたかを判定する関数
    戻り値：押されていればTrue
    """
    for event in pg.event.get():
        if event.type == pg.QUIT:
            quit_game()
        if event.type == pg.KEYDOWN and event.key == pg.K_SPACE:
            return True
    return False


def wait_space(screen: pg.Surface):
    """
    Spaceキーが押されるまで，今の画面のまま待つ関数
    引数 screen：画面Surface
    """
    clock = pg.time.Clock()
    pg.event.clear(pg.KEYDOWN)  # 前の場面で押されたキーは無視する
    while not is_space_pressed():
        pg.display.update()
        clock.tick(FPS)


def show_message(screen: pg.Surface, title: str, lines: list[str], guide: str):
    """
    文字だけの画面を表示して，Spaceキーを待つ関数
    引数1 screen：画面Surface
    引数2 title：大きく書く文字列
    引数3 lines：その下に1行ずつ書く文字列のリスト
    引数4 guide：いちばん下に書く，操作の説明
    """
    screen.fill(BLACK)
    draw_text(screen, title, 64, (WIDTH//2, 170))
    for i, line in enumerate(lines):
        draw_text(screen, line, 28, (WIDTH//2, 290+i*52))
    draw_text(screen, guide, 24, (WIDTH//2, 580), GRAY)
    wait_space(screen)


def title_screen(screen: pg.Surface):
    """
    虹色が流れるタイトル画面を表示して，Spaceキーを待つ関数
    引数 screen：画面Surface
    """
    clock = pg.time.Clock()
    time = 0  # 表示してからのフレーム数
    pg.event.clear(pg.KEYDOWN)  # 前の場面で押されたキーは無視する
    while not is_space_pressed():
        screen.fill(BLACK)
        for i in range(WIDTH//50):  # 画面の上と下を流れる光
            for y in (24, HEIGHT-36):
                pg.draw.rect(screen, get_rainbow(i*18 - time*3), (i*50+8, y, 34, 12), 0, 6)
        for i, char in enumerate("ゲーミングこうかとん"):  # 1文字ずつ色を変える
            draw_text(screen, char, 84, (145+i*90, 160), get_rainbow(i*36 - time*3))
        for i, rgb in enumerate(COLORS):
            img = pg.transform.scale_by(tint_image(load_image("2"), rgb), 1.5)
            screen.blit(img, img.get_rect(center=(WIDTH//2-170+i*340, 305)))
            draw_text(screen, COLOR_NAMES[i], 24, (WIDTH//2-170+i*340, 385), rgb)
        draw_text(screen, "Fで切り替え", 24, (WIDTH//2, 310))
        draw_text(screen, "体と同じ色の足場にだけ乗れる", 28, (WIDTH//2, 445))
        draw_text(screen, "← →：移動　　Space：ジャンプ　　F：体の色を切り替える", 24, (WIDTH//2, 495))
        draw_text(screen, "Space：始める", 28, (WIDTH//2, 565), GRAY)
        pg.display.update()
        clock.tick(FPS)
        time += 1


def play_stage(screen: pg.Surface, name: str) -> str:
    """
    1つのステージを，終わるまで遊ぶ関数．ミスしたときは最初からやり直す
    引数1 screen：画面Surface
    引数2 name：拡張子を除いた地図のファイル名
    戻り値：終わり方（"clear"：クリア／"expelled"：退学）
    """
    clock = pg.time.Clock()
    game = Game(name)
    while True:
        for event in pg.event.get():
            if event.type == pg.QUIT:
                quit_game()
            if event.type == pg.KEYDOWN and event.key in JUMP_KEYS:
                game.player.jump()
            if event.type == pg.KEYDOWN and event.key in COLOR_KEYS:
                game.player.change_color()
        game.keys = pg.key.get_pressed()
        game.update()
        if game.result == "miss":
            game = Game(name)
        elif game.result != "":
            return game.result
        game.draw(screen)
        pg.display.update()
        clock.tick(FPS)


def main():
    """
    タイトルから結末までを，順番に表示する関数
    「python gaming_kokaton.py test1」のように書くと，stage/test1.txtだけを試せる
    """
    pg.display.set_caption("ゲーミングこうかとん")
    screen = pg.display.set_mode((WIDTH, HEIGHT))
    pg.key.stop_text_input()  # 日本語入力がオンのままでも，Fキーが効くようにする
    if len(sys.argv) > 1:
        print(play_stage(screen, sys.argv[1]))
        quit_game()
    while True:
        title_screen(screen)
        show_opening(screen)
        progress = Progress()
        result = ""
        while result != "expelled" and not progress.is_finished():
            number = select_stage(screen, progress)
            result = play_stage(screen, str(number))
            if result == "clear":
                progress.cleared.add(number)
        if result == "expelled":
            show_expelled(screen)
        else:
            show_clear(screen)


if __name__ == "__main__":
    pg.init()
    main()
