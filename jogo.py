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
pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
pygame.mixer.set_num_channels(16)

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
NOTAS = {
    "A2": 110, "A#2": 117, "B2": 123,
    "C3": 131, "C#3": 139, "D3": 147, "D#3": 156, "E3": 165, "F3": 175, "F#3": 185, "G3": 196, "G#3": 208, "A3": 220, "A#3": 233, "B3": 247,
    "C4": 262, "C#4": 277, "D4": 294, "D#4": 311, "E4": 330, "F4": 349, "F#4": 370, "G4": 392, "G#4": 415, "A4": 440, "A#4": 466, "B4": 494,
    "C5": 523, "C#5": 554, "D5": 587, "D#5": 622, "E5": 659, "F5": 698, "F#5": 740, "G5": 784, "G#5": 831, "A5": 880, "A#5": 932, "B5": 988,
    "C6": 1047, "C#6": 1109, "D6": 1175, "D#6": 1245, "E6": 1319, "F6": 1397, "F#6": 1480, "G6": 1568, "G#6": 1661, "A6": 1760, "A#6": 1865, "B6": 1976,
    "PAUSA": 0
}

def gerar_wav_memoria(sequencia, volume=0.35, volume_ruido=1.0, overdrive=1.0):
    taxa_amostragem = 22050
    dados_audio = bytearray()

    for nota, duracao_ms in sequencia:
        num_amostras = int(taxa_amostragem * (duracao_ms / 1000.0))
        vozes = nota.split("+")  # "C5+E5" vira ["C5", "E5"]

        for i in range(num_amostras):
            mistura = 0.0

            for voz in vozes:
                if voz == "RUIDO":
                    sinal = random.uniform(-1.0, 1.0) * overdrive
                    fade = 1.0 if i < num_amostras * 0.6 else 1.0 - ((i - num_amostras * 0.6) / (num_amostras * 0.4))
                    ganho = volume_ruido
                else:
                    freq = NOTAS.get(voz, 0)  # PAUSA = 0, fica em silêncio
                    sinal = math.sin(2 * math.pi * freq * i / taxa_amostragem) * overdrive
                    fade = min(1.0, (num_amostras - i) / 200)
                    ganho = volume

                sinal = max(-1.0, min(1.0, sinal))  # distorção (hard clipping)
                mistura += sinal * ganho * fade

            # Divide pelo número de vozes para não estourar o volume
            amostra = int(mistura / len(vozes) * 32767)
            dados_audio.extend(struct.pack("<h", amostra))

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(taxa_amostragem)
        wav_file.writeframes(dados_audio)
    return buffer.getvalue()
    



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

WAV_EFEITOS = {
    nome: gerar_wav_memoria(
        seq,
        volume=0.5 if nome in ("dano", "quebrar", "queda", "gameover") else 0.3,
        overdrive=6.0 if nome in ("dano", "quebrar", "queda", "gameover") else 1.0
    )
    for nome, seq in EFEITOS.items()
}

SONS = {
    nome: pygame.mixer.Sound(file=io.BytesIO(wav))
    for nome, wav in WAV_EFEITOS.items()
}

def tocar_efeito(nome):
    som = SONS.get(nome)
    if som:
        som.stop()  # se esse mesmo som já estiver tocando, recomeça
        som.play()  # não trava o jogo e mistura com os outros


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
            [".", "1", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "~", "."],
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
        }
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
tela.tag_config("DBug", foreground="#000000",background="#FF00FF")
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
    
    if mapa_base[nova_linha][nova_coluna] not in ("#", " ", "/"):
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
