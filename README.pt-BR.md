<div align="center">

<img src="docs/assets/snes-native-banner.webp" alt="snes-native — arte conceitual de execução nativa AOT do Super Nintendo e Super Famicom" width="100%" />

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

## Compilar e usar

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

Teclado: setas = direcional; Z/X = B/A; A/S = Y/X; Q/W = L/R; Shift = Select;
Enter = Start; F1 = RESET do hardware; Escape/fechar janela = sair. O adaptador Windows
também mapeia o controle XInput 1; validação física é separada.
`--input-script gravacao.txt` aceita linhas `quadro-inicial quadro-final Botão`, com
final exclusivo e nomes em inglês. Os eventos passam pelo controle original.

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
  Uma parada AOT_MISS é informada como tal. Jogar exige Windows x64.
- A biblioteca e as configurações ficam em `.local/launcher/`. Remover uma entrada nunca apaga arquivos.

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

Windows x64 é o host inicial. Linux x64 e macOS Apple Silicon são metas, com
adaptadores interativos e comportamento ainda não qualificados. A PPU de software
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
