# snes-native

[English](README.md) · [Tutorial](https://fabegalo.github.io/native-projects/pt-br/tutorials/#snes-native) · [Downloads](https://github.com/fabegalo/snes-native/releases)

Prepare um cartucho de Super Nintendo ou Super Famicom offline e execute o código do 65C816 e do SPC700 nativamente no computador.

<p align="center">
  <img src="docs/assets/donkey-kong-country-2.png" width="320" height="240" alt="Diddy Kong salta no convés do navio pirata" />
  <img src="docs/launcher-library.png" width="380" alt="Biblioteca do Super Nintendo com cinco capas de cartuchos" /><br />
  <sub>Donkey Kong Country 2 · Primeira fase após 4.800 quadros e biblioteca do launcher no Windows.</sub>
</p>

## Download e instalação

1. Baixe o [pacote do seu sistema](https://github.com/fabegalo/snes-native/releases), compare o SHA-256 com o valor publicado e extraia o arquivo para uma pasta sua. Os binários não têm assinatura digital.
2. Abra o `snes-native` e confira **Configurações → Ferramentas de preparação**. A primeira preparação também compila os componentes de hardware compartilhados e pode levar alguns minutos.
3. Em **Firmware**, adicione o **IPL de 64 bytes do SPC700** do seu console. Em **Biblioteca**, adicione seu cartucho `.sfc` ou `.smc` descompactado. Jogos e firmware não acompanham o pacote.
4. Clique em **Preparar** e depois em **Jogar**. Ajuste as teclas em **Configurações → Controles**. Pressione **Esc** ou feche a janela para encerrar a sessão e gravar os dados salvos.

O launcher busca as capas que faltam no Libretro e as guarda para uso offline. Imagens locais têm prioridade. Você pode desativar os downloads em **Configurações**.

**RetroAchievements** é opcional no launcher para Windows, Linux e macOS. Entre em **Configurações → RetroAchievements → Conta** para usar o modo casual em cartuchos compatíveis. A preparação já inclui a biblioteca.

<details>
<summary>Requisitos, adaptadores e dados salvos</summary>

- **Windows 10/11** — Python, CMake e Ninja já vêm no pacote. A primeira preparação baixa e verifica o LLVM 23.1.7 e pede confirmação para instalar componentes Microsoft que faltarem.
- **Linux** — glibc 2.39+, X11 ou XWayland. Python, CMake e Ninja já vêm no pacote. Confirme a instalação de componentes que faltarem pelo APT, DNF ou pacman.
- **macOS 14.4+** — Python, CMake e Ninja já vêm no pacote. Na primeira preparação, confirme a instalação das ferramentas da Apple se solicitado. O aplicativo não é notarizado.
- Para jogar, é preciso uma saída de áudio. Super Game Boy, BS-X, Sufami Turbo e placas uPD7725 podem precisar de mídias adicionais no painel do jogo.
- **Dados salvos** exporta e importa arquivos de bateria do mesmo tamanho e mantém uma cópia `.bak` na importação. A versão empacotada guarda `state/` na pasta de dados do usuário, fora da instalação. Para mudar a pasta, use `SNN_DATA_DIR`. Consulte **Sobre** para verificar atualizações e extraia cada versão em uma pasta separada.

</details>

## Compatibilidade comprovada

Nas sessões de *Super Mario World* e *Donkey Kong Country* no Windows x64, os controles funcionaram e houve som. Campanhas completas, fidelidade ao hardware e uso interativo nas demais plataformas ainda precisam de validação. Jogos com Super FX podem perder velocidade sob carga. Consulte os [resultados dos testes](docs/evidence.md).

[Gothicvania v1.0.0](docs/gothicvania-native.png) também rodou no Windows x64. Jogo de Tom D, arte adaptada de ansimuz (CC0).

Se a sessão parar com **AOT_MISS** (código 3), clique em **Preparar** novamente para incluir o código recém-identificado e tente outra vez. A sessão não compila código durante o jogo.

## Compilar do código-fonte

<details>
<summary>Windows x64 · ferramentas e comandos</summary>

Use Git, Python 3.10+, Ninja e um compilador C++20. No Windows, use o terminal de desenvolvedor x64 com o Windows SDK e as bibliotecas do MSVC. O script verifica o CMake 4.5.2 e o CMake baixa e verifica o LLVM 23.1.7 automaticamente. O launcher requer Qt 6.12.1.

```powershell
git clone --recurse-submodules https://github.com/fabegalo/snes-native.git
cd snes-native
$cmakeBin = python scripts/bootstrap_cmake.py
if ($LASTEXITCODE) { throw "CMake" }
$env:PATH = "$cmakeBin;$env:PATH"
python scripts/bootstrap_qt.py windows-x64 --root .local/qt --cache .local/release-cache
if ($LASTEXITCODE) { throw "Qt" }
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DSNN_LAUNCHER=ON "-DCMAKE_PREFIX_PATH=$PWD/.local/qt/windows-x64"
cmake --build build --parallel 3
ctest --test-dir build --output-on-failure
python scripts/snes.py prepare "game.sfc" --ipl "ipl.rom"
python scripts/snes.py play "game.sfc" --ipl "ipl.rom"
```

Use os caminhos dos seus arquivos. Consulte `python scripts/snes.py --help` para ver as opções de adaptadores e de execução sem janela.

Para compilar com RetroAchievements, instale o [SDK opcional](https://github.com/fabegalo/native-achievements/tree/42862c413ccb1176c8495c46a29fd45ae7f65c5a), configure o CMake com `-DNativeAchievements_DIR=<pasta do SDK>` e entre na conta em Configurações. O modo casual funciona com cartuchos compatíveis. Ficam de fora Super Game Boy, BS-X e Sufami Turbo.

</details>

## Créditos e licença

[Arquitetura](docs/architecture.md) · Hardware baseado no [ares](https://github.com/ares-emulator/ares) · [BSD-3-Clause](LICENSE) · [Avisos de terceiros](THIRD_PARTY_NOTICES.md)

Projeto independente, sem vínculo com a Nintendo.
