<div align="center">

<img src="docs/assets/snes-native-banner.png" alt="snes-native — arte conceitual de execução nativa AOT do Super Nintendo e Super Famicom" width="100%" />

</div>

<sub>Arte conceitual, não uma captura do runtime. Super FX e outros chips mostrados são metas futuras, não funcionalidades certificadas.</sub>

# snes-native

**Software original do Super Nintendo, execução nativa preparada offline.**

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Arquitetura](docs/architecture.md) · [Evidências](docs/evidence.md) · [Licenças](THIRD_PARTY_NOTICES.md)

Projeto experimental em C++20/CMake para a família Super Nintendo / Super Famicom.
O launcher identifica o cartucho, prepara operações nativas do 65C816 e SPC700
offline, compila a máquina e inicia pelo vetor RESET do software original.
Um único estado de hardware do ares integra barramentos, clocks, DMA/HDMA,
NMI/IRQ, PPU1/PPU2, WRAM/VRAM/OAM/CGRAM/SRAM e S-DSP. O SNES comum não tem dashboard.

**Não há promessa de compatibilidade genérica ou fidelidade física certificada.**
Consulte as evidências datadas. Importado, compilado, renderizando e jogável são
estados diferentes. Nenhum jogo comercial está certificado como jogável.
Não distribuímos jogos, firmware, RAM capturada ou traduções de software proprietário.

Nos testes locais em Windows x64, o mantenedor relatou boa apresentação, som
audível e controles funcionando em **Super Mario World (USA)** e
**Donkey Kong Country (USA, Rev 2)**. Campanhas completas, save/load pelo próprio
jogo e fidelidade ao hardware continuam sem certificação. Veja as [evidências](docs/evidence.md).

![Gothicvania executando pelo código original do cartucho homebrew recompilado](docs/gothicvania-native.png)

Saída real de sessão nativa Windows x64: Gothicvania v1.0.0, iniciado por eventos
gravados do controle SNES. Homebrew de Tom D; arte CC0 adaptada de ansimuz.
A captura demonstra a cena alcançada, não certificação do jogo completo ou do hardware.

## Download e instalação

Os pacotes são publicados em [GitHub Releases](https://github.com/fabegalo/snes-native/releases).
São **pré-versões alfa**: espere funcionalidades ausentes e falhas.
Instalar não exige clone, configuração de compilador para o launcher nem conhecimento de programação.

| Pacote | Situação |
| --- | --- |
| `snes-native-<versão>-windows-x64.zip` | Compilado e testado pela CI. Launcher, preparação e sessões interativas validados com software original na máquina Windows x64 do mantenedor ([evidências](docs/evidence.md)) |
| `snes-native-<versão>-windows-arm64.zip` | Compilado e testado pela CI. Não executado em hardware ARM64: não validado |
| `snes-native-<versão>-linux-x64.tar.gz`, `…-linux-arm64.tar.gz` | Compilados e testados pela CI, inclusive uma sessão interativa SDL 3 com drivers fictícios de vídeo/áudio. Nunca executados com tela, áudio ou controle reais: não validados |
| `snes-native-<versão>-macos-x64.zip`, `…-macos-arm64.zip` | Como no Linux: compilados e testados pela CI, não validados com tela, áudio ou controle reais de um Mac |

Uma versão só é publicada quando os seis pacotes passam na compilação, em todos os testes, na
verificação de conteúdo e num teste de instalação limpa (preparar e executar um cartucho de teste
próprio, sem janela e numa janela de sessão) na CI. A página da versão mostra o resumo SHA-256 de
cada arquivo.

**Windows**

1. Baixe o zip e confira no PowerShell:
   `(Get-FileHash .\snes-native-<versão>-windows-x64.zip -Algorithm SHA256).Hash`
   deve ser igual ao resumo `sha256:` mostrado ao lado do arquivo na página da versão.
2. Extraia para um caminho curto seu, por exemplo `C:\Games\snes-native`. A pasta do pacote
   só é lida; ela pode ser substituída por uma versão nova a qualquer momento.
3. Execute `snes-native.exe`. Os binários não são assinados: o Windows SmartScreen pode pedir
   confirmação (*Mais informações → Executar assim mesmo*).

**Linux**

1. Confira o download: `sha256sum snes-native-<versão>-linux-x64.tar.gz` deve mostrar o
   resumo exibido na página da versão.
2. Extraia numa pasta sua: `tar -xzf snes-native-<versão>-linux-x64.tar.gz`.
3. Execute `./snes-native` dentro da pasta extraída. Qt e SDL 3 vêm no pacote.

**macOS**

1. Confira o download: `shasum -a 256 snes-native-<versão>-macos-arm64.zip` deve mostrar o
   resumo exibido na página da versão.
2. Extraia (duplo clique ou `ditto -x -k <zip> .`) numa pasta sua.
3. O app não é notarizado. Remova a quarentena do download uma vez, no Terminal:
   `xattr -dr com.apple.quarantine <pasta extraída>`, e abra `snes-native.app`.

### Requisitos

- **Windows** 10 ou 11, x64 (ARM64 não validado). Para **preparar** jogos (uma vez por jogo e
  versão): as [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
  gratuitas, 2022 ou mais novas, com *Desenvolvimento para desktop com C++* e o componente
  *Ferramentas do Clang C++ para Windows*. Os headers e bibliotecas da Microsoft não podem ser
  redistribuídos, por isso não estão no pacote. Um LLVM em `C:\Program Files\LLVM` também é
  detectado, ainda com as Build Tools. Python 3.15, CMake 3.31 e Ninja vêm no pacote.
- **Linux** x64 ou ARM64 com glibc 2.39 ou mais nova (Ubuntu 24.04, Debian 13, Fedora 40 ou
  mais novos) e sessão X11 ou XWayland. A plataforma X11 do Qt pode exigir
  `sudo apt install libxcb-cursor0`. Para preparar jogos:
  `sudo apt install clang cmake ninja-build python3` (ou os equivalentes da sua distribuição:
  Clang com C++20, CMake 3.24+, Ninja, Python 3.10+).
- **macOS** 12 ou mais novo, Intel ou Apple silicon. Para preparar jogos: as Xcode Command Line
  Tools (`xcode-select --install`) e CMake, Ninja e Python 3.10+, por exemplo
  `brew install cmake ninja python`.
- **Configurações → Ferramentas de preparação** mostra o que foi encontrado e o que falta.
  Sessões interativas precisam de uma saída de áudio.
- Disco: 50–120 MB para o pacote, mais os jogos preparados na pasta de dados (tamanhos
  medidos nas [evidências](docs/evidence.md)). Testado em CPU x64 de 8 núcleos com 40 GB de RAM;
  a primeira preparação compila o hardware compartilhado e leva vários minutos.

### Primeiros passos

1. **Firmware**: adicione o IPL do SPC700 (exatamente 64 bytes) extraído do seu próprio console.
   Consoles comuns não têm outra BIOS. Nada é incluído.
2. **Biblioteca**: *Adicionar arquivos*, *Adicionar pasta* ou arraste cartuchos `.sfc` / `.smc`
   brutos que você possui. Os arquivos são referenciados no lugar e apenas lidos.
3. Cartuchos adaptadores (Super Game Boy, BS-X, Sufami Turbo) e placas uPD7725: escolha a mídia
   no painel do jogo (veja [Adaptadores](#compilar-do-código-fonte) abaixo).
4. **Preparar** traduz o cartucho offline e compila sua máquina nativa.
5. **Jogar** abre a janela da sessão. As teclas ficam em **Configurações → Controles**; Escape ou
   fechar a janela encerra a sessão e grava o save.
6. **Dados salvos**, no painel do jogo, abre, exporta ou importa o save de bateria do cartucho.
   A importação precisa ter o mesmo tamanho; o save anterior é mantido como arquivo `.bak`.

Seus dados nunca ficam na pasta do pacote. Eles estão em `%LOCALAPPDATA%\snes-native` no Windows
(Linux `~/.local/share/snes-native`, macOS `~/Library/Application Support/snes-native`;
`SNN_DATA_DIR` substitui): `launcher/` (biblioteca, configurações, controles), `content/`
(pastas sugeridas de ROMs e firmware), `state/` (saves), `aot/` (máquinas preparadas e os
últimos diagnósticos de imagem/áudio), `build/` (o hardware compartilhado compilado) e `discovery/`.

### Atualizações

**Sobre → Verificar atualizações** consulta o GitHub Releases por uma versão mais nova no canal
escolhido (*Estável*, *Beta* ou *Alpha*; *Automático* segue a versão instalada). Nada é baixado
ou instalado automaticamente. Para atualizar, extraia o pacote novo em outra pasta (ou substitua
a antiga) e inicie: biblioteca, configurações, controles, referências de firmware e saves continuam
na pasta de dados. As máquinas preparadas são recompiladas uma vez, pois a versão faz parte da
chave do cache.

### Compatibilidade comprovada

Só o que foi medido é afirmado; as [evidências](docs/evidence.md) datadas têm os hashes,
contadores e limites exatos. A validação desta versão usou o pacote Windows x64 extraído.

**Já observamos gameplay no Windows x64 em 6 dos 20 jogos comerciais previstos para a primeira Stable.**
São cinco cartuchos de SNES e um jogo de Sufami Turbo. Faltam 14 demonstrações de
gameplay. Há mais um jogo de Game Boy sem o conjunto original do adaptador. BS-X,
homebrew, testes próprios, revisões e replays não aumentam essa contagem.

A matriz reúne evidências de várias versões. Frio significa preparação sem capturas
anteriores. A duração em quadros identifica uma sessão documentada. A recarga exige
ver o arquivo no próprio jogo em outro processo. NT significa não testado.

| Software | Frio | Boot | Gameplay e duração | Gravação | Recarga no jogo | Campanha |
| --- | --- | --- | --- | --- | --- | --- |
| Yoshi's Island (EUA) rev. 1, Super FX 2 | ✓ | ✓ | Relato anterior de 1-1, 36.000. Tutorial de boas-vindas nesta rodada, 7.200 | Inicialização | Três arquivos NEW | NT |
| A Link to the Past (EUA) rev. 0 | ✓ | ✓ | Casa do Link, 6.000 | Registro | Slot 1, três corações | NT |
| Super Mario World (EUA) rev. 0 | ✓ | ✓ | Yoshi's House, 2.700 | SRAM inalterada | Três arquivos vazios | NT |
| Donkey Kong Country (EUA) rev. 2 | ✓ | ✓ | Primeira fase, 9.000 | Sem progresso | NT | NT |
| Donkey Kong Country 2 (EUA) rev. 1 | ✓ | ✓ | Pirate Panic, 9.000 | Inicialização | Arquivos vazios | NT |
| Sailor Moon S Fuwa Fuwa Panic 2 (Japão), Sufami Turbo A | ✓ | ✓ | Partida, 3.600 | n/a | n/a | NT |
| Donkey Kong (World) rev. 1, Super Game Boy | NT | NT | NT | NT | NT | NT |
| BS-X (Japão) rev. 1, sem transmissão | ✓ | ✓ | Cidade, 6.200 | Registro | Cidade | NT |
| Gothicvania v1.0.0 (homebrew) | ✓ | ✓ | Pulo e ataque, 600 | n/a | n/a | NT |

As principais lacunas são desempenho sustentado com áudio, progresso confirmado após
uma fase, mais jogos comerciais com PAL e coprocessadores e campanhas completas.

O gameplay foi conduzido por entrada gravada, salvo quando há relato do mantenedor.
Experimental, sem jogo comercial validado: uPD7725 (família DSP-1) e SA-1 (apenas programas de
teste próprios), Super Game Boy (apenas fixture de ligação), transmissões e memory packs do
BS-X, slot B do Sufami Turbo e todo cartucho PAL. Nenhum jogo está certificado como completo,
e não se afirma fidelidade ao console físico.

### Limitações conhecidas

- Sessões no Linux, macOS e Windows ARM64 não estão validadas em hardware real: a CI só as
  executa com os drivers fictícios do SDL (Linux/macOS) ou sem janela (ARM64). Relatos são bem-vindos.
- Preparar um jogo exige um compilador C++ no seu computador (Microsoft C++ Build Tools com Clang
  no Windows, Clang no Linux, Xcode Command Line Tools no macOS); eles não são redistribuíveis.
- A preparação estática não está comprovada completa para nenhum jogo. Uma sessão que alcança
  código não preparado para com **AOT_MISS** (código 3) em vez de interpretá-lo; *Preparar* de
  novo inclui o que foi registrado. Nada é compilado enquanto o jogo roda.
- As teclas do teclado são configuráveis; o controle 1 (XInput no Windows, qualquer gamepad do SDL
  no Linux e macOS) tem layout fixo. Controles físicos e a tela de save de cada jogo não estão certificados.
- Jogos com Super FX têm pouca margem de velocidade: num Ryzen 7 5700X3D ocioso, Yoshi's Island
  rodou a 62–71 fps (o NTSC é 60), mas a cerca de 45 fps com outros programas ocupando o
  processador. A PPU com precisão de pixel ocupa cerca de metade do tempo de cada quadro.
- Binários sem assinatura nem notarização; sem instalador automático nem autoatualização.

### Solução de problemas

| Sintoma | O que fazer |
| --- | --- |
| *Faltam ferramentas de build C++* | Instale as Build Tools com os componentes acima e use *Configurações → Ferramentas de preparação → Verificar de novo* |
| O primeiro *Preparar* leva minutos | Esperado: o hardware compartilhado é compilado uma vez; os jogos seguintes o reutilizam |
| *Add the SPC700 IPL…* / *must contain exactly 64 bytes* | Adicione seu próprio dump do IPL de 64 bytes na página Firmware |
| *AOT_MISS* ou código de saída 3 | A sessão alcançou código não preparado. *Prepare* de novo e jogue. Informe o jogo e o log |
| *session state is locked* | Uma sessão anterior terminou de forma anormal. Depois de confirmar que nenhuma sessão está rodando, apague `session.lock` na pasta `state` do jogo |
| *No working waveOut audio device* / *No working audio device* | Conecte ou ative uma saída de áudio e inicie de novo |
| macOS: *"snes-native" não pode ser aberto* ou *libSDL3 … não verificado* | Execute `xattr -dr com.apple.quarantine <pasta extraída>` uma vez |
| Linux: *could not load the Qt platform plugin "xcb"* | `sudo apt install libxcb-cursor0` (ou o equivalente da sua distribuição) |
| Erros de build citando caminhos longos | Extraia o pacote num caminho curto como `C:\Games\snes-native` |
| O antivírus remove `snn-machine.exe` | É a máquina compilada no seu computador em `aot\`; libere a pasta de dados |

O log de tarefas do launcher mostra a saída da CLI; a última imagem (`last-frame.ppm`), os
primeiros dez segundos de áudio (`last-audio.wav`) e os contadores (`session-result.json`) ficam
na pasta da máquina preparada em `aot\`. Eles derivam dos seus jogos: não os publique.

### Licenças e atribuições

Código próprio e launcher: BSD-3-Clause ([LICENSE](LICENSE)). O pacote também contém o ares
(ISC, com seus avisos), Qt 6.8 (LGPL-3.0, ligado dinamicamente e substituível; os fontes exatos
estão em `licenses/Qt/SOURCES.txt`), Python (PSF), CMake (BSD-3-Clause e suas bibliotecas),
Ninja (Apache-2.0) e o runtime C++ da Microsoft (termos de redistribuição do Visual Studio)
no Windows, e SDL 3 (Zlib) no Linux e macOS.
Veja [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) e a pasta `licenses/` do pacote.
Nenhuma ROM, BIOS, firmware ou tradução de software proprietário é distribuída. Super Nintendo e
Super Famicom são marcas da Nintendo; este projeto não tem afiliação com a Nintendo.

## Compilar do código-fonte

Requisitos: Git, Python 3.10+, CMake 3.24+, Ninja e Clang com suporte a C++20.
No Windows x64, também são necessários os headers/bibliotecas MSVC e o Windows SDK
instalados. Use um terminal de desenvolvimento C++ x64 com `clang-cl`, CMake e Ninja
no PATH. O projeto não instala ferramentas automaticamente.

```powershell
git clone --recurse-submodules https://github.com/fabegalo/snes-native.git
cd snes-native
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl
cmake --build build --parallel 3
ctest --test-dir build --output-on-failure
python scripts/snes.py import "content/roms/snes/seu-jogo.sfc"
python scripts/snes.py prepare "content/roms/snes/seu-jogo.sfc"
python scripts/snes.py play "content/roms/snes/seu-jogo.sfc"
```

`prepare` gera C++ e compila a máquina antes da sessão. Também analisa os arquivos
originais para antecipar escritas constantes na RAM, laços de geração de código,
cópias constantes de ROM para RAM, escritas literais do SM83, blocos e rotinas de
transferência ao SPC700, além do que um loader do driver de áudio já enviado recebe depois. Essas variantes são compiladas antes da primeira execução, sem depender
de capturas obtidas ao jogar. `play` reutiliza um cache válido.
Durante a execução, a máquina não chama compilador. `preparation.json` registra
a análise e informa que a cobertura integral do jogo ainda não está comprovada.
Uma variante desconhecida continua causando **AOT_MISS (código 3)**, sem fallback
oculto. Capturas antigas de RAM são entradas adicionais opcionais para diagnóstico.
Não há fallback interpretado nem JIT para a CPU principal, o SPC700 ou o SM83 do SGB.

Coloque seus arquivos originais autorizados nestes locais (crie as pastas após clonar):

| Conteúdo | Caminho local |
| --- | --- |
| Cartuchos SNES descompactados, `.sfc`/`.smc` | `content/roms/snes/` |
| IPL do SPC700, exatamente 64 bytes | `content/firmware/spc700/ipl.rom` |
| Cartucho BS-X original (perfil experimental) | `content/firmware/satellaview/original/` |
| Dumps BS-X modificados, mantidos separados | `content/firmware/satellaview/modified/` |
| Jogos Game Boy compatíveis com SGB (perfil experimental) | `content/roms/super-game-boy/` |
| Cartuchos SGB1/SGB2 e boot ROM de 256 bytes | `content/firmware/super-game-boy/` |

O SNES comum não exige BIOS de inicialização separada. O IPL pertence ao processador
de áudio; use `--ipl caminho/ipl.rom` para mudar seu local. Não aceitamos arquivos
compactados ou interleaved. Cabeçalho de copiador de 512 bytes é reconhecido sem
modificar o original. Metadados de cabeçalho não comprovam autenticidade.
Jogos exclusivos de Game Boy Color não são compatíveis com o hardware SGB1/SGB2.

Cartuchos adaptadores são reconhecidos pelo cabeçalho e recebem as mídias secundárias
como opções somente leitura; mídia que não pertence ao perfil é recusada:

| Adaptador (cartucho principal) | Opções |
| --- | --- |
| Super Game Boy / Super Game Boy 2 | `--gb-rom <cartucho Game Boy>` e `--gb-boot <boot ROM correspondente de 256 bytes>`, ambos obrigatórios; apenas mappers linear, MBC1, MBC3 e MBC5 |
| Satellaview / BS-X | `--bs-memory <pack mask ROM de 512 KiB>`, ou `--bs-flash <pack de 1 MiB>` com `--bs-flash-info <identidade do chip>`; nenhum serial é inventado |
| Sufami Turbo | `--slot-a` / `--slot-b <cartucho Sufami Turbo>` |

Esses perfis são experimentais. Fixtures próprias exercitam a ligação dos componentes, e o
BIOS original do Sufami Turbo já rodou com um cartucho fornecido, e o cartucho BS-X original
chegou à própria cidade e manteve o cadastro do jogador entre sessões, sem memory pack
(veja as evidências). Conteúdo de transmissão, o boot original de SGB e o comportamento
completo dos adaptadores não estão certificados. O launcher desktop repassa essas opções (abaixo).

Para uma sessão limitada sem janela:

```powershell
python scripts/snes.py play "content/roms/snes/seu-jogo.sfc" --headless --frames 600
```

Teclado padrão (configurável com `--controls` ou no launcher): setas = direcional; Z/X = B/A; A/S = Y/X; Q/W = L/R; Shift = Select;
Enter = Start; F1 = RESET do hardware; Escape/fechar janela = sair. O adaptador Windows
também mapeia o controle XInput 1; o adaptador SDL 3 (Linux/macOS, compilado quando o SDL 3 3.2+
é encontrado, `-DSNN_SDL3=ON` para exigi-lo) mapeia o primeiro gamepad do SDL nas mesmas posições.
Validação física é separada.
`--input-script gravacao.txt` aceita linhas `quadro-inicial quadro-final Botão`, com
final exclusivo e nomes em inglês. Os eventos passam pelo controle original. `--controls teclas.txt` aceita linhas `Botão Tecla`
(`Start Return`, `A K`); as teclas são A–Z, 0–9, F1–F12, setas (Up/Down/Left/Right), Return,
Space, Shift, Control, Tab e Backspace.

Importações, traduções, executáveis, capturas e diagnósticos ficam em `.local/`,
ignorada pelo Git. Saves usam `.local/state/<SHA-256 da ROM>/save.ram`, fora do cache,
com validação de tamanho e substituição atômica.
Perfis de adaptador usam `.local/state/<perfil>/<SHA-256>/`; saves de mídias secundárias
com bateria usam `.local/state/media/<SHA-256 da mídia>/`. O launcher impede sessões simultâneas
no mesmo save. Encerramento forçado pode deixar `session.lock`; remova somente depois
de verificar que a sessão terminou. Diagnósticos guardam o último quadro PPM, até dez
segundos iniciais de PCM estéreo de 48 kHz em WAV e contadores reais em JSON.
Capturas de descoberta têm limite de 1 GiB/200 arquivos por combinação ROM/IPL.
Não publique esses dados de software proprietário.

### Launcher desktop

**snes-native** é um front end desktop opcional em Qt 6 sobre `scripts/snes.py`: barra
lateral com Início, Biblioteca, Firmware, Configurações e Sobre, em inglês ou português do
Brasil. Não liga código de hardware nem AOT e não imita menu de console.

- **Biblioteca** referencia seus cartuchos `.sfc` / `.smc` onde estão; os originais são
  apenas lidos. `scripts/content.py` identifica cada arquivo, então mapeamento, chip de
  aprimoramento e região vêm do mesmo importador da CLI. Um PNG/JPEG/WebP com o mesmo nome,
  ao lado do arquivo ou numa pasta `covers/`, substitui a arte de cartucho gerada.
- **Firmware** seleciona o IPL de 64 bytes do SPC700 passado à CLI com `--ipl`.
- **Mídia do adaptador**: para um cartucho SGB, BS-X ou Sufami Turbo, o painel do jogo referencia
  sua mídia (cartucho de Game Boy e boot ROM do SGB, pack BS Memory, cartuchos dos slots A/B) e
  a repassa com as opções da CLI acima; a CLI valida e informa as recusas.
- **Preparar / Jogar** executam `snes.py prepare|play`, mostrando as etapas e a saída da CLI.
  Uma parada AOT_MISS é informada como tal. Jogar exige Windows, ou SDL 3 no Linux e macOS.
- No código-fonte, a biblioteca e as configurações ficam em `.local/launcher/`; um pacote usa a pasta de dados (veja [Download e instalação](#download-e-instalação)). Remover uma entrada nunca apaga arquivos.

Com Qt 6.4+ em `CMAKE_PREFIX_PATH`, o build do projeto o inclui (`SNN_LAUNCHER=AUTO`, o padrão,
o ignora sem Qt; `ON` exige Qt e `OFF` o omite). Também é possível compilá-lo sozinho; no Windows,
o windeployqt copia o runtime do Qt para junto do executável:

```powershell
cmake -S launcher -B build/launcher -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=<Qt>/msvc2022_64
cmake --build build/launcher
ctest --test-dir build/launcher --output-on-failure
```

Os testes importam apenas arquivos sintéticos e controlam a janela real em modo offscreen.

## Escopo

O primeiro perfil executável é o cartucho comum sem CPU adicional. O importador
reconhece cabeçalhos LoROM, HiROM e ExHiROM e identifica chips comuns. Hardware
ambíguo ou sem suporte é recusado na preparação. CPU e DMA compartilham o barramento.

Windows x64 é o host inicial e validado. Windows ARM64, Linux e macOS (pelo adaptador SDL 3)
compilam e passam na CI, mas o comportamento interativo em hardware real não está qualificado. A PPU de software
Original é selecionada; Native/Enhanced não está implementada e deverá preservar
estado, efeitos e temporização.

SGB1/SGB2, Satellaview/BS-X e Sufami Turbo têm perfis de adaptador experimentais
(acima); cada um ainda exige evidência própria com o firmware original. Placas uPD7725
(família DSP-1/1B/2/3/4) têm um perfil experimental `necdsp`: a fiação das placas do ares
fixado, o seu dump de firmware de 8 KiB (programa+dados) via `--dsp-firmware` e cada
endereço do programa vinculado offline a semântica compilada; o interpretador do uPD7725
foi removido. Só um programa uPD7725 próprio foi executado; nenhum jogo DSP nem firmware
DSP da Nintendo está validado. Cartuchos Super FX têm um perfil experimental `superfx`: a
placa GSU-RAM e o dispositivo GSU do ares fixado, sem o despachante de opcodes do GSU; cada
byte executado é vinculado offline pela sua origem física (ROM do cartucho, RAM do GSU ou
linha de cache escrita pela CPU). Só um cartucho Super FX de teste próprio foi executado;
nenhum jogo Super FX está validado (nenhum está disponível localmente), e o clock do MARIO
Chip 1 (Star Fox) usa a suposição de 21,44 MHz do ares fixado, não qualificada. Cartuchos
SA-1 têm um perfil experimental `sa1`: a placa e o dispositivo SA-1 do ares fixado, com o SA-1
executando as mesmas operações 65C816 offline da CPU principal em seu próprio contexto,
vinculadas pelos endereços do MMC, da I-RAM e da BW-RAM. Só um cartucho SA-1 de teste próprio
foi executado; nenhum jogo SA-1 está validado (nenhum está disponível localmente). uPD96050 (ST010/ST011), CX4, S-DD1, SPC7110, outros chips, SNES Jr./SFC Jr. e periféricos exigem
implementação e evidências próprias. Código presente no upstream não comprova suporte.
A cidade/menu BS-X pertence ao cartucho original, que é executado a partir dele;
nenhuma interface de BIOS é inventada.

Consulte a [arquitetura](docs/architecture.md), a [revisão fixada](deps.lock.json),
as [instruções de manutenção](AGENTS.md) e os [avisos de terceiros](THIRD_PARTY_NOTICES.md).
Código próprio BSD-3-Clause. Sem afiliação com Nintendo ou projetos de referência.
