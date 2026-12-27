# Versão Android (Kivy). Mapas e sons são lidos do seu jogo.py original.
import io, math, os, random, struct, wave
from collections import deque
from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.utils import get_color_from_hex
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

PASTA = os.path.dirname(os.path.abspath(__file__))
FONTE = os.path.join(PASTA, "PressStart2P-Regular.ttf")

# Pega do jogo.py só os dados (notas, sons e fases), sem executar o tkinter.
# No APK o Python vira .pyc, por isso a cópia jogo.txt.
caminho_jogo = os.path.join(PASTA, "jogo.txt")
if not os.path.exists(caminho_jogo):
    caminho_jogo = os.path.join(PASTA, "jogo.py")
with open(caminho_jogo, encoding="utf-8") as arquivo:
    codigo = arquivo.read()

def trecho(inicio, fim):
    a = codigo.index(inicio)
    return codigo[a:codigo.index(fim, a)]

dados = {"io": io, "math": math, "random": random, "struct": struct, "wave": wave}
exec(trecho("NOTAS = {", "WAV_EFEITOS = {"), dados)
exec(trecho("fases = [", "total_colecionaveis = sum"), dados)
fases = dados["fases"]

CORES = {}
for chars, cor in (("0", "1900FF"), ("Mx", "FF3333"), ("$@", "FFD700"), ("ERN", "00FF37"),
                   ("#_", "FFFFFF"), ("-", "6D6D6D"), ("+*!", "7700FF"), ("/", "00FFF2"),
                   ("\\", "FF9100"), ("?|=", "794E00"), (".", "2C2C2C"), ("~", "218D00"),
                   ("§", "FFFAB4"), ("123456789", "FF00FF")):
    for c in chars:
        CORES[c] = cor

def pintar(ch):
    if ch == " ":  # ponto preto mantém o alinhamento
        return "[color=#000000].[/color]"
    return f"[color=#{CORES.get(ch, 'FFFFFF')}]{ch}[/color]"


class Labirinto(App):
    title = "Jogo de Labirinto"

    def build(self):
        self.sons = {}
        for i, (nome, seq) in enumerate(dados["EFEITOS"].items()):
            forte = nome in ("dano", "quebrar", "queda", "gameover")
            destino = os.path.join(self.user_data_dir, f"som{i}.wav")
            with open(destino, "wb") as f:
                f.write(dados["gerar_wav_memoria"](
                    seq, volume=0.5 if forte else 0.3, overdrive=6.0 if forte else 1.0))
            self.sons[nome] = SoundLoader.load(destino)

        raiz = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        self.placar = self.texto(0.09)
        self.tela = Label(font_name=FONTE, markup=True, halign="center", size_hint_y=0.49)
        self.placa = self.texto(0.12)
        controles = GridLayout(cols=3, spacing=dp(6), size_hint_y=0.30)
        for botao in (None, ("^", -1, 0), None, ("<", 0, -1), None, (">", 0, 1),
                      None, ("v", 1, 0), None):
            if botao is None:
                controles.add_widget(Widget())
                continue
            seta, dl, dc = botao
            b = Button(text=seta, font_name=FONTE, font_size=sp(24))
            b.bind(on_press=lambda _, dl=dl, dc=dc: self.mover(dl, dc))
            controles.add_widget(b)
        for w in (self.placar, self.tela, self.placa, controles):
            raiz.add_widget(w)

        self.reiniciar()
        self.tela.bind(size=self.atualizar_tela)
        Window.bind(on_key_down=self.tecla)  # setas, para testar no PC
        Clock.schedule_interval(self.mover_inimigo, 0.8)
        return raiz

    def texto(self, altura):
        r = Label(font_name=FONTE, font_size=sp(11), color=get_color_from_hex("#FFFF00"),
                  size_hint_y=altura, halign="center", valign="middle")
        r.bind(size=r.setter("text_size"))
        return r

    def tecla(self, _, key, *args):
        direcao = {273: (-1, 0), 274: (1, 0), 275: (0, 1), 276: (0, -1)}.get(key)
        if direcao:
            self.mover(*direcao)
            return True

    def tocar(self, nome):
        som = self.sons.get(nome)
        if som:
            som.stop()
            som.play()

    def reiniciar(self, *_):
        self.dinheiro, self.vida, self.fase, self.ativo = 0, 3, 0, True
        self.carregar_fase()

    def carregar_fase(self):
        fase = fases[self.fase]
        self.mapa = [l.copy() for l in fase["mapa"]]
        self.total = sum(l.count("§") for l in self.mapa)
        self.pegos = 0
        self.linha, self.coluna = fase["jogador"]
        self.inimigo = fase["inimigo"]
        self.placa.text = ""
        self.atualizar_tela()

    def atualizar_tela(self, *_):
        if not self.ativo:
            return
        self.placar.text = (f"Sala: {self.fase + 1}  Vida: {self.vida}\n\n"
                            f"Dinheiro: {self.dinheiro}  Itens: {self.pegos}/{self.total}")
        mapa = [l.copy() for l in self.mapa]
        mapa[self.linha][self.coluna] = "0"
        if self.inimigo:
            l, c = self.inimigo
            mapa[l][c] = "M"
        self.tela.font_size = max(1, min(self.tela.width / len(mapa[0]),
                                         self.tela.height / len(mapa)))
        self.tela.text = "\n".join("".join(map(pintar, l)) for l in mapa)

    def encerrar(self, mensagem, cor, som="gameover"):
        self.ativo = False
        self.tocar(som)
        self.placa.text = ""
        self.tela.font_size = self.tela.width / 20
        self.tela.text = f"[color=#{cor}]{mensagem}[/color]"
        Clock.schedule_once(self.reiniciar, 5)

    def perder_vida(self):
        self.vida -= 1
        self.tocar("dano")
        if self.vida <= 0:
            self.encerrar("GAME OVER!", "FF0000")
            return True
        return False

    def colisao(self):
        if self.ativo and self.inimigo == (self.linha, self.coluna):
            if not self.perder_vida():
                self.inimigo = fases[self.fase]["inimigo"]

    def mover(self, dl, dc):
        if not self.ativo:
            return
        l, c = self.linha + dl, self.coluna + dc
        celula = self.mapa[l][c]
        if celula in ("#", " ", "/"):
            return
        if celula in ("$", "@"):
            self.dinheiro += 1 if celula == "$" else 10
            self.tocar("moeda" if celula == "$" else "tesouro")
            self.mapa[l][c] = "-"
        elif celula == "x":
            if self.perder_vida():
                return
        elif celula == "E":
            if self.pegos == self.total:
                if self.fase + 1 < len(fases):
                    self.fase += 1
                    self.carregar_fase()
                    self.tocar("fase")
                else:
                    self.encerrar(f"YOU WIN!\n\nOuro Total: {self.dinheiro}", "00FF00", "vitoria")
                return
            self.placa.text = "encontre todos os colecionaveis!"
        elif celula == "R":
            if self.fase > 0:
                self.fase -= 1
                self.carregar_fase()
            else:
                self.encerrar("voce desistiu!", "EEFF00")
            return
        elif celula in ("+", "*"):
            self.vida += 1 if celula == "+" else 3
            self.tocar("vida")
            self.mapa[l][c] = "-"
        elif celula == "_":
            self.tocar("fechar")
            self.mapa[l][c] = "#"
        elif celula == "?":
            self.tocar("placa")
            self.placa.text = fases[self.fase]["placa"] or "Não há mensagem para esta placa."
        elif celula in ("-", "~", "\\"):
            self.placa.text = ""
        elif celula == ".":
            self.tocar("queda")
            self.encerrar("Você caiu!\nGAME OVER!", "FF0000")
            return
        elif celula == "=":
            self.tocar("quebrar")
            self.mapa[l][c] = "."
        elif celula == "!":
            self.tocar("chave")
            self.mapa[l][c] = "-"
            f = fases[self.fase]
            if None not in (f["Key"], f["KeyL"], f["KeyC"]):
                self.mapa[f["KeyL"]][f["KeyC"]] = f["Key"]
        elif celula == "§":
            self.tocar("reliquia")
            self.pegos += 1
            self.mapa[l][c] = "-"
            self.placa.text = "colecionavel encontrado!"
        elif celula == "1":
            self.tocar("DUMMY!")
        self.linha, self.coluna = l, c
        self.colisao()
        self.atualizar_tela()

    def proximo_passo(self):
        fila = deque([(self.inimigo, None)])
        vistos = {self.inimigo}
        while fila:
            (l, c), primeiro = fila.popleft()
            if (l, c) == (self.linha, self.coluna):
                return primeiro
            for p in ((l - 1, c), (l + 1, c), (l, c - 1), (l, c + 1)):
                if p not in vistos and self.mapa[p[0]][p[1]] not in ("#", " ", "\\"):
                    vistos.add(p)
                    fila.append((p, primeiro or p))

    def mover_inimigo(self, _):
        if self.ativo and self.inimigo:
            passo = self.proximo_passo()
            if passo:
                self.inimigo = passo
                self.colisao()
                self.atualizar_tela()
            self.tocar("passo")


Labirinto().run()
