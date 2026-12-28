import tkinter as tk
from collections import deque
import io
import math
import struct
import wave
import random
import pygame
import pyglet
import os
import sys
try:
    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
    pygame.mixer.set_num_channels(16)
    AUDIO_ATIVO = True
except pygame.error:
    AUDIO_ATIVO = False

janela = tk.Tk()
janela.title("Jogo de Labirinto")
janela.config(bg="black")
janela.attributes("-fullscreen", True)

def carregar_fonte_embutida(nome_arquivo):
    # Encontra o caminho correto dentro do .exe (sys._MEIPASS) ou na pasta local
    if hasattr(sys, "_MEIPASS"):
        caminho = os.path.join(sys._MEIPASS, nome_arquivo)
    else:
        caminho = os.path.join(os.path.abspath("."), nome_arquivo)
    
    if os.path.exists(caminho):
        pyglet.font.add_file(caminho)
        return "Press Start 2P"
    return "Courier" # Plano B caso o arquivo não seja encontrado

FONTE_JOGO = carregar_fonte_embutida("PressStart2P-Regular.ttf")

dineiro = 0
vida = 3
jogo_ativo = True
fase_atual = 0
placa_mensagem = None
colecionaveis = 0

# Variáveis que serão preenchidas pela função carregar_fase()
linha, coluna = 0, 0
inimigo_linha, inimigo_coluna = 0, 0
inimigo_inicio = (0, 0)
mapa_base = []
# --- SISTEMA DE EFEITOS SONOROS 8-BIT (SEM MÚSICA DE FUNDO) ---

# --- SISTEMA DE ÁUDIO: 15 INSTRUMENTOS 8-BIT ---
TAXA = 22050

# Todas as notas de C1 a B7, calculadas a partir de A4 = 440 Hz
_NOMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTAS = {
    f"{nome}{oitava}": 440 * 2 ** ((oitava * 12 + i - 57) / 12)
    for oitava in range(1, 8)
    for i, nome in enumerate(_NOMES)
}


# --- ONDAS BÁSICAS ---
def pulso(p, largura=0.5):
    return 1.0 if p % 1.0 < largura else -1.0


def triangulo(p):
    return round((4 * abs(p % 1.0 - 0.5) - 1) * 7.5) / 7.5  # em degraus, como no NES


def serra(p):
    return round((2 * (p % 1.0) - 1) * 7.5) / 7.5


# --- INSTRUMENTOS ---
PERCUSSAO = ("bumbo", "caixa", "chimbal", "tom", "prato")

# nome: (onda, ataque em s, decaimento, vibrato, ganho)
MELODICOS = {
    # Sopro
    "flauta":     (triangulo, 0.040, 0, 0.008, 1.00),
    "clarinete":  (pulso, 0.025, 0, 0.000, 0.55),
    "trompete":   (lambda p: pulso(p, 0.25), 0.012, 0, 0.004, 0.60),
    "saxofone":   (lambda p: 0.6 * serra(p) + 0.4 * pulso(p, 0.3), 0.030, 0, 0.010, 0.70),
    "tuba":       (lambda p: 0.8 * triangulo(p) + 0.2 * pulso(p), 0.060, 0, 0.000, 0.90),
    # Corda
    "violino":    (serra, 0.070, 0, 0.012, 0.65),
    "violoncelo": (lambda p: 0.7 * serra(p) + 0.3 * triangulo(p / 2), 0.100, 0, 0.006, 0.75),
    "violao":     (lambda p: pulso(p, 0.25), 0.002, 9, 0.000, 0.75),
    "harpa":      (triangulo, 0.002, 6, 0.000, 1.00),
    "baixo":      (lambda p: 0.75 * triangulo(p) + 0.25 * pulso(p), 0.003, 5, 0.000, 0.90),
}


def gerar_voz(instrumento, freq, total):
    """Devolve as amostras (entre -1 e 1) de um instrumento tocando uma nota."""
    amostras = []
    fase = ruido = anterior = 0.0
    for i in range(total):
        t = i / TAXA
        if instrumento == "bumbo":
            fase += (45 + 130 * math.exp(-t * 30)) / TAXA
            v = triangulo(fase) * math.exp(-t * 14)
        elif instrumento == "caixa":
            if i % 2 == 0:
                ruido = random.uniform(-1, 1)
            fase += 185 / TAXA
            v = (0.75 * ruido + 0.25 * triangulo(fase)) * math.exp(-t * 18)
        elif instrumento == "chimbal":
            novo = random.choice((-1.0, 1.0))
            v = (novo - anterior) * 0.5 * math.exp(-t * 60)
            anterior = novo
        elif instrumento == "tom":
            fase += freq * (1 + 0.8 * math.exp(-t * 20)) / TAXA
            v = triangulo(fase) * math.exp(-t * 9)
        elif instrumento == "prato":
            v = random.uniform(-1, 1) * math.exp(-t * 6)
        else:
            onda, ataque, queda, vibrato, ganho = MELODICOS[instrumento]
            fase += freq * (1 + vibrato * math.sin(2 * math.pi * 6 * t)) / TAXA
            v = onda(fase) * min(1.0, t / ataque) * math.exp(-t * queda) * ganho
        amostras.append(v * min(1.0, (total - i) / 200))  # evita estalo no fim
    return amostras


def gerar_wav(sequencia, instrumento="trompete", ruido="caixa", volume=0.3):
    """Cada voz pode ser: "C5", "flauta:C5", "bumbo", "RUIDO" ou "PAUSA".
    Junte vozes com "+", por exemplo: "violino:E5+baixo:C3+bumbo".
    """
    dados = bytearray()
    for nota, duracao_ms in sequencia:
        total = int(TAXA * duracao_ms / 1000)
        vozes = []
        for voz in nota.split("+"):
            if voz == "PAUSA":
                continue
            if voz == "RUIDO":
                inst, n = ruido, "A2"
            elif voz in PERCUSSAO:
                inst, n = voz, "A2"
            elif ":" in voz:
                inst, n = voz.split(":")
            else:
                inst, n = instrumento, voz
            vozes.append(gerar_voz(inst, NOTAS[n], total))

        for i in range(total):
            mistura = sum(v[i] for v in vozes) / max(1, len(vozes))
            amostra = max(-1.0, min(1.0, mistura * volume))
            dados += struct.pack("<h", int(amostra * 32767))

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(TAXA)
        arquivo.writeframes(dados)
    return buffer.getvalue()


# --- QUAL INSTRUMENTO CADA EFEITO DO JOGO USA ---
# efeito: (instrumento das notas, percussão usada no "RUIDO", volume)
ARRANJO = {
    "moeda":    ("harpa", "chimbal", 0.35),
    "tesouro":  ("trompete", "prato", 0.30),
    "vida":     ("flauta", "chimbal", 0.35),
    "dano":     ("saxofone", "caixa", 0.50),
    "chave":    ("violao", "chimbal", 0.35),
    "fase":     ("baixo", "bumbo", 0.45),
    "gameover": ("violoncelo", "prato", 0.50),
    "vitoria":  ("violino", "prato", 0.35),
    "passo":    ("tom", "chimbal", 0.25),
    "quebrar":  ("tom", "caixa", 0.50),
    "fechar":   ("tuba", "bumbo", 0.50),
    "queda":    ("tuba", "prato", 0.50),
    "placa":    ("clarinete", "chimbal", 0.30),
    "reliquia": ("harpa", "prato", 0.40),
    "DUMMY!":   ("trompete", "saxofone", 0.35),
}


def gerar_todos(efeitos):
    return {
        nome: gerar_wav(seq, *ARRANJO.get(nome, ("trompete", "caixa", 0.3)))
        for nome, seq in efeitos.items()
    }

EFEITOS = {
    "moeda": [("B4", 70), ("E5", 140)],
    "tesouro": [("C4", 80), ("E4", 80), ("G4", 80), ("C5", 180)],
    "vida": [("E4", 90), ("G4", 90), ("C5", 180)],
    "dano": [("E3", 120), ("C3", 200)],
    "chave": [("A4", 80), ("C5", 80), ("E5", 80), ("A5", 200)],
    "fase": [("D5", 100), ("C5", 100), ("E5", 150)],
    "gameover": [("C4+C5", 200), ("B4+B5", 200), ("A4+A5", 200), ("G4+G5", 450)],
    "vitoria": [("C5", 120), ("D5", 120), ("E5", 120), ("F5", 120), ("G5", 150), ("C6", 350)],
    "passo" :[("RUIDO+D3",25)],
    "quebrar": [("RUIDO", 120), ("A2+RUIDO", 100)],
    "fechar": [("RUIDO", 120), ("C3", 100),("A2",100)],
    "queda": [("G4", 80), ("E4", 80), ("C4", 80), ("RUIDO", 250)],
    "placa":[("C5",50),("D5",50)],
    "reliquia":[("G4",100),("A#4",100),("D5",100),("E5",100),("F#5",100)],
    "DUMMY!":[("G4+G3",200),("A#4",200),("D5+D4+A#4",200),("E5",200),("F#5+D3",200),("PAUSA",100),("E5+F#3+A3",200),("PAUSA",100),("D5",200),("G4+G3",200),("A#4",200),("D5+D4+A#4",200),("E5",200),("F#5+D3",200),("PAUSA",100),("E5+F#3+A3",200),("PAUSA",100),("F#5",200),("G5+G4+A#3+D4",200),("D5",200),("A#4",200),("D5+D#3+A#3+G3",200),("C#5",200),("A#4",200),("G4",200),("D#4",200),("F#4+D3+F#3+A3",200),("E4",200),("D4",200),("F#4",200),("G4+G3",200),("D4+D3",200),("G4+G3",200)],
    
}

WAV_EFEITOS = gerar_todos(EFEITOS)


if AUDIO_ATIVO:
    SONS = {
        nome: pygame.mixer.Sound(file=io.BytesIO(wav))
        for nome, wav in WAV_EFEITOS.items()
    }
else:
    SONS = {}



def tocar_efeito(nome):
    if not AUDIO_ATIVO:
        return
    som = SONS.get(nome)
    if som:
        som.stop()
        som.play()

fases = [
    {
        "jogador": (6, 1),
        "inimigo": None,
        "placa": "perigo! masmorra a frente",
        "KeyL" : None,
        "KeyC" : None,
        "Key": None,
        "mapa": [
            [".", ".", ".", ".", ".", ".", ".", ".", ".", ".", ".", ".", ".", "."],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "#", "#", "#"],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "#", "#", "#"],
            [".", "~", "~", "~", "~", "~", "~", "~", "?", "~", "~", "E", "#", "#"],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "E", "#", "#"],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "#", "#", "#"],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "#", "#", "#"],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
            [".", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
            [".", ".", ".", ".", ".", ".", ".", ".", ".", ".", ".", ".", ".", "."],
        ]
            
    },
    {
        
        "jogador": (2, 3),
        "inimigo": None,
        "placa": "proxima sala: labirinto com um monstro (dica: o '!' é uma chave)",
        "KeyL" : None,
        "KeyC" : None,
        "Key": None,
        "mapa": [
            ["#", "#", "#", "#", "#", "#", "#", " ", " ", " ", " ", " ", " ", " "],
            ["#", "R", "-", "-", "-", "-", "#", " ", " ", " ", " ", " ", " ", " "],
            ["#", "-", "-", "-", "-", "-", "#", "#", "#", "#", "#", "#", "#", "#"],
            ["#", "-", "-", "-", "-", "$", "-", "-", "-", "-", "x", "-", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "#", "#", "#", "#", "#", "#", "-", "#"],
            ["#", "@", "§", "-", "-", "-", "#", " ", " ", " ", " ", ".", "=", "."],
            ["#", "#", "#", "#", "#", "#", "#", " ", " ", " ", " ", ".", "=", "."],
            [" ", " ", " ", " ", " ", " ", " ", " ", " ", " ", " ", ".", "=", "."],
            [" ", " ", " ", " ", " ", " ", " ", " ", " ", " ", " ", ".", "=", "."],
            [" ", " ", " ", " ", " ", " ", " ", " ", " ", " ", " ", ".", "=", "."],
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "_", "#"],
            ["#", "?", "~", "~", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "~", "~", "~", "-", "#", "#", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "~", "~", "~", "+", "#", "#", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "E", "~", "~", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"],
        ]
    },
    {
        "jogador": (2, 1),
        "inimigo": (7, 14),
        "placa": None,
        "KeyL" : 8,
        "KeyC" : 14,
        "Key": "E",
        "mapa": [
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"],
            ["#", "R", "-", "-", "#", "-", "-", "-", "$", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "-", "#", "-", "#", "#", "#", "#", "#", "#", "-", "#", "-", "#"],
            ["#", "-", "#", "-", "-", "-", "-", "-", "x", "-", "-", "#", "-", "#", "-", "#"],
            ["#", "-", "#", "#", "#", "#", "#", "-", "#", "#", "-", "#", "-", "\\","-", "#"],
            ["#", "-", "-", "-", "$", "-", "#", "-", "-", "#", "-", "-", "-", "#", "-", "#"],
            ["#", "#", "#", "-", "#", "-", "#", "#", "-", "#", "/", "#", "#", "#", "-", "#"],
            ["#", "@", "-", "-", "#", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "!", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "-", "#"],
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"],
        ]
    },
    {
        "jogador": (4, 1),
        "inimigo": None,
        "placa": None,
        "KeyL" : 1,
        "KeyC" : 10,
        "Key": "E",
        "mapa": [
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"],
            ["#", "!", "-", "-", "-", "§", "-", "-", "-", "-", "-", "#"],
            ["#", "#", "#", "#", "#", "-", "#", "#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#", "-", "#", "#", "#", "#", "#", "#"],
            ["#", "-", "-", "-", "-", "§", "-", "-", "-", "-", "§", "#"],
            ["#", "R", "#", "#", "#", "-", "#", "#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#", "-", "#", "#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#", "§", "#", "#", "#", "#", "#", "#"],
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"]
            
        ]
    },
    {
        "jogador": (4, 1),
        "inimigo": None,
        "placa": None,
        "KeyL" : 1,
        "KeyC" : 9,
        "Key": "-",
        "mapa": [
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"],
            ["#", "R", "-", "-", "-", "-", "-", "-", "-", "#", "§", "#"],
            ["#", "-", "-", "≈", "≈", "≈", "-", "-", "-", "#", "#", "#"],
            ["#", "-", "-", "≈", "≈", "≈", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "!", "§", "≈", "-", "-", "-", "#", "-", "#"],
            ["#", "-", "-", "≈", "≈", "≈", "-", "-", "-", "#", "-", "#"],
            ["#", "-", "-", "≈", "≈", "≈", "-", "-", "-", "#", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "-", "-", "-", "#", "E", "#"],
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"]
                
        ]
    },
    {
        "jogador": (4, 1),
        "inimigo": None,
        "placa": None,
        "KeyL" : 1,
        "KeyC" : 10,
        "Key": "E",
        "mapa": [
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"],
            ["#", "R", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "!", "-", "1", "-", "-", "-", "-", "-", "-", "-", "#"],
            ["#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#", "#"]
                
        ]
    },
]
total_colecionaveis = sum(linha.count("§") for linha in fases[fase_atual]["mapa"])

monito = tk.Label(
    janela,
    text=f"Sala: 1 | Dinheiro: {dineiro} | Vida: {vida}| colecionaveis: {colecionaveis}",
    font=(FONTE_JOGO, 10),
    bg="black",
    fg="yellow"
)
monito.pack(padx=20, pady=(20, 10))

tela = tk.Text(
    janela,
    font=(FONTE_JOGO, 14),
    bg="black",
    fg="white",
    bd=0,
    highlightthickness=0,
    state="disabled"
)
tela.pack(padx=20, pady=(10, 20))

placa_texto = tk.Label(
    janela,
    text="",
    font=(FONTE_JOGO, 10),
    bg="black",
    fg="#FFFF00",
)
placa_texto.pack(padx=20, pady=(20, 10))

tela.tag_config("jogador", foreground="#1900FF")
tela.tag_config("agua", foreground="#000075")
tela.tag_config("perigo", foreground="#FF3333")
tela.tag_config("tesouro", foreground="#FFD700")
tela.tag_config("saida", foreground="#00FF37")
tela.tag_config("parede", foreground="#FFFFFF")
tela.tag_config("chão", foreground="#6D6D6D")
tela.tag_config("vida", foreground="#7700FF")
tela.tag_config("paredeFalsaJogador", foreground="#00FFF2")
tela.tag_config("paredeFalsaMostro", foreground="#FF9100")
tela.tag_config("placa", foreground="#794E00")
tela.tag_config("vazio", foreground="#2C2C2C")
tela.tag_config("planta", foreground="#218D00", justify="center")
tela.tag_config("mistico", foreground="#FFFAB4", justify="center")
tela.tag_config("DBug", foreground="#FF00FF",background="#000000")
def atualizar_placar():
    monito.config(text=f"Sala: {fase_atual + 1} | Dinheiro: {dineiro} | Vida: {vida}| colecionaveis: {colecionaveis}/{total_colecionaveis}")

def carregar_fase(indice):
    global total_colecionaveis
    global colecionaveis
    global mapa_base, linha, coluna, inimigo_linha, inimigo_coluna, inimigo_inicio
    dados = fases[indice]
    global placa_mensagem
    total_colecionaveis = sum(linha.count("§") for linha in fases[fase_atual]["mapa"])

    colecionaveis = 0
    placa_mensagem = dados["placa"]

    # Faz uma cópia limpa do mapa da fase selecionada
    mapa_base = [l.copy() for l in dados["mapa"]]
    linha, coluna = dados["jogador"]
    
    if dados["inimigo"] is not None:
        inimigo_linha, inimigo_coluna = dados["inimigo"]
        inimigo_inicio = dados["inimigo"]
    else:
        inimigo_linha, inimigo_coluna = None, None
        inimigo_inicio = (0, 0)
    
    # Ajusta automaticamente a largura e altura da tela ao tamanho da nova sala!
    tela.config(width=len(mapa_base[0]), height=len(mapa_base))
    atualizar_placar()
    atualizar_tela()

def atualizar_tela():
    if not jogo_ativo:
        return
    mapa = [l.copy() for l in mapa_base]
    mapa[linha][coluna] = "0"
    if inimigo_linha is not None and inimigo_coluna is not None:
        mapa[inimigo_linha][inimigo_coluna] = "M"

    tela.config(state="normal")
    tela.delete("1.0", tk.END)

    for l in mapa:
        for char in l:
            if char == "0":
                tela.insert(tk.END, char, "jogador")
            elif char in ("M", "x"):
                tela.insert(tk.END, char, "perigo")
            elif char in ("$", "@"):
                tela.insert(tk.END, char, "tesouro")
            elif char in ("E","R","N"):
                tela.insert(tk.END, char, "saida")
            elif char in ("#","_"):
                tela.insert(tk.END, char, "parede")
            elif char in ("-"):
                tela.insert(tk.END, char, "chão")
            elif char in ("+", "*","!"):
                tela.insert(tk.END, char, "vida")
            elif char == "/":
                tela.insert(tk.END, char, "paredeFalsaJogador")
            elif char == "\\":
                tela.insert(tk.END, char, "paredeFalsaMostro")
            elif char in ("?", "|","="):
                tela.insert(tk.END, char, "placa")
            elif char == ".":
                tela.insert(tk.END, char, "vazio")
            elif char in ("~",):
                tela.insert(tk.END, char, "planta")
            elif char in ("§",):
                tela.insert(tk.END, char, "mistico")
            elif char in ("1","2","3","4","5","6","7","8","9"):
                tela.insert(tk.END, char, "DBug")
            elif char == "≈":
                tela.insert(tk.END, char, "agua")
            else:
                tela.insert(tk.END, char)
        tela.insert(tk.END, "\n")

    tela.config(state="disabled")

def encerrar_jogo(mensagem, cor):

    global jogo_ativo
    jogo_ativo = False
    if "WIN" in mensagem:
        tocar_efeito("vitoria")
    else:
        tocar_efeito("gameover")
    tela.config(state="normal", width=20, height=8)
    tela.delete("1.0", tk.END)
    tela.tag_config("fim", foreground=cor, justify="center")
    tela.insert("1.0", f"\n\n{mensagem}", "fim")
    tela.config(state="disabled")
    placa_texto.config(text="")
    for tecla in ("<Up>", "<Down>", "<Left>", "<Right>"):
        janela.unbind(tecla)
    janela.after(5000,janela.destroy)

def verificar_colisao_inimigo():
    global vida, inimigo_linha, inimigo_coluna
    if not jogo_ativo or inimigo_linha is None:
        return
    if linha == inimigo_linha and coluna == inimigo_coluna:
        vida -= 1
        tocar_efeito("dano")
        atualizar_placar()
        if vida <= 0:
            encerrar_jogo("GAME OVER!", "red")
        else:
            # Volta o monstro para o ponto inicial da sala atual
            inimigo_linha, inimigo_coluna = inimigo_inicio

def mover(d_linha, d_coluna):
    global linha, coluna, dineiro, vida, fase_atual
    if not jogo_ativo:
        return

    nova_linha = linha + d_linha
    nova_coluna = coluna + d_coluna
    
    if mapa_base[nova_linha][nova_coluna] not in ("#", " ", "/","≈"):
        celula = mapa_base[nova_linha][nova_coluna]

        if celula == "$":
            dineiro += 1
            tocar_efeito("moeda")
            mapa_base[nova_linha][nova_coluna] = "-"
            atualizar_placar()
        elif celula == "@":
            dineiro += 10
            tocar_efeito("tesouro")
            mapa_base[nova_linha][nova_coluna] = "-"
            atualizar_placar()
        elif celula == "x":
            vida -= 1
            tocar_efeito("dano")
            atualizar_placar()
            if vida <= 0:
                encerrar_jogo("GAME OVER!", "red")
                return
        elif celula == "E":
            global colecionaveis
            global total_colecionaveis
            # Verifica se ainda existe uma próxima sala na lista
            if colecionaveis == total_colecionaveis:
                if fase_atual + 1 < len(fases):
                    fase_atual += 1
                    carregar_fase(fase_atual)
                    tocar_efeito("fase")
                    return
                else:
                    encerrar_jogo(f"YOU WIN!\n\nOuro Total: {dineiro}", "#00FF00")
                    return
            else:
                placa_texto.config(text="encontre todos os colecionaveis!")
        elif celula == "R":
            # Verifica se ainda existe uma próxima sala na lista
            if fase_atual - 1 > -1:
                fase_atual -= 1
                carregar_fase(fase_atual)
                return
            else:
                encerrar_jogo(f"voce desistiu!", "#EEFF00")
                return
        elif celula == "+":
            vida += 1
            tocar_efeito("vida")
            mapa_base[nova_linha][nova_coluna] = "-"
            atualizar_placar()
        elif celula == "*":
            vida += 3
            tocar_efeito("vida")
            mapa_base[nova_linha][nova_coluna] = "-"
            atualizar_placar()
        elif celula == "_":
            tocar_efeito("fechar")
            mapa_base[nova_linha][nova_coluna] = "#"
            atualizar_placar()
        elif celula == "?":
            tocar_efeito("placa")
            placa_texto
            global placa_mensagem
            if placa_mensagem:
                placa_texto.config(text=placa_mensagem)
                placa_texto.pack(padx=20, pady=(20, 10))
            else:
                placa_texto.config(text="Não há mensagem para esta placa.")
                placa_texto.pack(padx=20, pady=(20, 10))
        elif celula in ("-", "~", "\\"):
            placa_texto
            placa_texto.config(text="")
            placa_texto.pack(padx=20, pady=(20, 10))
        elif celula == ".":
            tocar_efeito("queda")
            encerrar_jogo("Você caiu!\nGAME OVER!", "red")
            return
        elif celula == "=":
            tocar_efeito("quebrar")
            mapa_base[nova_linha][nova_coluna] = "."
        elif celula == "!":
            tocar_efeito("chave")
            Key = fases[fase_atual]["Key"]
            KeyL = fases[fase_atual]["KeyL"]
            KeyC = fases[fase_atual]["KeyC"]
            mapa_base[nova_linha][nova_coluna] = "-"
            if not Key == None and not KeyL == None and not KeyC == None:
                mapa_base[KeyL][KeyC] = Key
        elif celula == "§":
            tocar_efeito("reliquia")
            colecionaveis += 1
            placa_texto.config(text="colecionavel encontrado!")
            mapa_base[nova_linha][nova_coluna] = "-"
            atualizar_placar()
            placa_texto.pack(padx=20, pady=(20, 10))
        elif celula == "1":

            tocar_efeito("DUMMY!")

        
                    
           
        linha = nova_linha
        coluna = nova_coluna
        verificar_colisao_inimigo()
        atualizar_tela()

def calcular_proximo_passo_bfs():
    fila = deque([(inimigo_linha, inimigo_coluna, [])])
    visitados = {(inimigo_linha, inimigo_coluna)}

    while fila:
        l, c, caminho = fila.popleft()
        if (l, c) == (linha, coluna):
            return caminho[0] if caminho else None

        for d_l, d_c in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            prox_l, prox_c = l + d_l, c + d_c
            if (prox_l, prox_c) not in visitados and mapa_base[prox_l][prox_c] not in ("#", " ", "\\"):
                visitados.add((prox_l, prox_c))
                fila.append((prox_l, prox_c, caminho + [(prox_l, prox_c)]))
    return None

def mover_inimigo():
    global inimigo_linha, inimigo_coluna
    if not jogo_ativo:
        return

    # Só calcula o movimento se existir um monstro na sala atual
    if inimigo_linha is not None:
        proximo_passo = calcular_proximo_passo_bfs()
        if proximo_passo:
            inimigo_linha, inimigo_coluna = proximo_passo
            verificar_colisao_inimigo()
            atualizar_tela()
        tocar_efeito("passo")
    # Mantém o loop sempre ativo para as próximas salas!
    janela.after(800, mover_inimigo)


janela.bind("<Up>", lambda e: mover(-1, 0))
janela.bind("<Down>", lambda e: mover(1, 0))
janela.bind("<Left>", lambda e: mover(0, -1))
janela.bind("<Right>", lambda e: mover(0, 1))
janela.bind("<Escape>", lambda e: encerrar_jogo("Jogo encerrado pelo jogador.", "yellow"))


# Inicia o jogo carregando a primeira sala (índice 0)
carregar_fase(0)
janela.after(750, mover_inimigo)  # -1 = repete para sempre
janela.mainloop()
