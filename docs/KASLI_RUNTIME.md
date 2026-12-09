# Kasli: ograniczony runtime bez Linuxa (Task 2)

Stan odbioru: **niezaliczony na Kasli**. Kod, linkowanie i symulacje są
oddzielnymi etapami. Nie wykonano startu obrazu RV32, pomiarów DDR/CPU ani
HIL. Nie ma gotowego fizycznego SoC ze switchem. Wyniki bieżącej próby
zostaną zapisane w `evidence/kasli-runtime-20261209/`; stare PASS nie
kwalifikują tego runtime'u.

## Kontrakt i własność

Konsument używa opublikowanego SCF6 z `3d0e9d9449207cb6e735548c693337237ad1520e`,
[CONTRACTS.md](../CONTRACTS.md), magic `0x53434636`, ABI `0x00020000`.
Negocjacja wymaga też opublikowanych capabilities i głębokości kolejki.
Nie wymyśla rejestru identyfikatora profilu, którego SCF6 nie publikuje.
Przed odczytem statusu sprawdza kontrakt; SCF5 jest odrzucany.
Stary klient SCF5 pozostaje niezmieniony; jawna opcja `--legacy-scf5`
służy wyłącznie odtworzeniu starego demonstratora i nie jest autodetekcją.

Jeden kontekst wykonuje kolejno: jeden odebrany pakiet, timery lwIP,
jedno zlecenie fabricu, odpowiedź i `App.loop()`. Kolejki mają po osiem
stałych elementów, liczą przepełnienia i high-water mark. Wyłącznie Runtime
posiada dostęp do klienta fabricu. Callback sieciowy przyjmuje `STAT`, nie
wykonuje MMIO. Nie ma sieciowego serwisu dowolnych zapisów ani dostępu do
FIFO RX z efektami ubocznymi. Diagnostyka wykonuje rzeczywiste odczyty
Wishbone statusu, ale nie jest sterownikiem transakcji urządzeń SPI.

Żaden drugi hart nie startuje. Przerwania pozostają wyłączone, lwIP działa
w istniejącym trybie `NO_SYS=1`; wykorzystano raw API, ARP/IPv4/ICMP/UDP/TCP
z przypiętego upstream 2.2.1, bez własnego stosu TCP/IP. Callbacki lwIP i
komponenty ESPHome nigdy nie pracują równolegle. Testy hostowe używają tego
samego kodu stosu i aplikacji; systemowy UDP przenosi jedynie ramki Ethernet
między testerem a netif, a Etherbone prowadzi do rzeczywistej symulacji RTL.
Nie jest to wykonanie na emulowanym ani fizycznym procesorze RV32.
Wspólny starszy test dwóch fabriców sprawdza zakończenie w limicie 4096
symulowanych cykli (plus 180 s ochrony harnessu); dawny limit 25 s czasu
hosta nie był pomiarem timingu FPGA. Porównanie liczników zakończenia, tagów i statusów błędów wszystkich ośmiu
slotów pozostaje obowiązkowe.

## Start, czas, pamięć i watchdog

Target ponownie wykorzystuje źródła Kasli v1.1: VexRiscv SMP skonfigurowany
jako **jeden hart**, gotowa netlista z I/D cache po 4 KiB, istniejące CRG
100 MHz, LiteDRAM i DDR 512 MiB. Zmiany źródła referencyjnego są ściśle
sprawdzanym patchem w pamięci, z kontrolą SHA-256. Oryginał nie jest edytowany.
Elaboracja nie wywołuje Vivado ani programowania. Wszystkie SFP TX są
wyłączone w logicznym targecie; piny slow-control nie są połączone.

Aplikacja ma osobny linker, istniejący LiteX `crt0.S` i GCC crtbegin/crtend.
Inicjalizuje data/BSS oraz konstruktory C++, a następnie `main` i runtime.
Wymaga **zgodnego BIOS-u LiteX, który wcześniej zainicjalizuje DDR** i
załaduje aplikację do `0x40000000`. Nie buduje się Linuxa/OpenSBI.
Nie potwierdzono startu ani pełnego obrazu BIOS+gateware. Nie wolno używać
starego BIOS-u binarnego z niezgodną mapą CSR nowego MAC-a/watchdoga.

Monotoniczny czas pochodzi z 64-bitowego, zatrzaskiwanego uptime LiteX,
a nie z timera przeprogramowywanego przez funkcję delay. Opóźnienia nie
karmią watchdoga. Heap `_sbrk` jest ograniczony do 256 KiB, stack ma
zarezerwowane 32 KiB w oknie aplikacji 8 MiB DDR. Linker sprawdza brak
nakładania obszarów. C++20 używa rzeczywistego libstdc++/newlib z xPack;
wyjątki, RTTI i blokady inicjalizacji wielowątkowej są wyłączone. Brak MPU,
guard-page i zmierzonego high-water mark fizycznego stosu.

Watchdog to istniejący rdzeń LiteX z resetem CRG, nominalnie 1 s. Karmienie
następuje tylko po zakończonym zdrowym obiegu krótszym niż 100 ms. Błąd
fabricu jest zatrzaskiwany; nie ma ponowień, replay ani automatycznego
clear trip. Trap/panic zaprzestaje karmienia. Watchdog sprzętowy i reset
nie są zaliczone przez licznik karmień w teście hostowym. Diagnostyka UART
jest nieblokująca i może pomijać bajty przy pełnym FIFO.

**Bezpieczeństwo wyjść nie zależy od runtime'u ani jego watchdoga.**
Aplikacja nie ustawia OE, nie odblokowuje slotów i nie kasuje interlocku.
SCF6 utrzymuje własne blokady i stany bezpieczne. Fizyczne poziomy, buforowanie,
stan przed konfiguracją FPGA i reakcja na utratę zegara wymagają niezależnej
kwalifikacji sprzętu i zewnętrznych zabezpieczeń.

## Minimalne ESPHome

Staging weryfikuje SHA-256 plików przypiętego ESPHome 2026.9.0, kopiuje core
do katalogu builda i stosuje dwa jawne punkty dispatch HAL/wake. Core
Application, Component, scheduler i helpers pozostają upstream. Entry point
`setup()` używa tego samego mechanizmu rejestracji co codegen. Jeden komponent
Heartbeat rejestruje interwał 1 s, potem wykonuje się rzeczywiste `App.loop()`.

To ograniczony port C++, nie ogólna platforma YAML ESPHome. Brak natywnego
API Home Assistant, OTA, TLS, trwałych preferences i źródła kryptograficznej
losowości; `random_bytes` zgłasza brak obsługi. Mutexy mają semantykę istniejących
jednokontekstowych platform ESPHome, nie są blokadami SMP. Nie uruchomiono tu
modułów Sampler/Zotino/Urukul ani adapterów urządzeń z równoległego Task 3.

## Switch i MAC: osobne granice walidacji

Źródła switcha pozostają w jego projekcie. Przypięty eksport:
`53e4a1329672b329d96154b01e302af84c1ec35b`, z handoffem
`docs/RISCV_HANDOFF.md`. `SwitchCPUMAC` ponownie wykorzystuje **LiteEth SRAM MAC**
(4 RX, 2 TX, po 2048 B) i podaje wiązania `switch_system.cpu_rx_* / cpu_tx_*`.
Są to 8-bitowe VALID/READY/LAST, bez preambuły/FCS; switch pozostaje właścicielem
padding/FCS. MAC nie dodaje drugiego CRC ani własnej logiki przełączania.

MAC SRAM i fabric są uncached, odpowiednio `0x80000000` i `0x81000000`.
Sterownik kopiuje bounded ramki między SRAM i lwIP, zwalnia jeden RX descriptor
nawet po błędzie, nie czeka na pełny TX i używa fence przed start. To nie DMA;
nie ma deskryptorów ani buforów DMA w cache DDR. Mapa CSR pochodzi z nowej
elaboracji, nie z ręcznie wymyślonych nagłówków.

Logiczny target eksportuje strumienie CPU do integracji. **Nie instancjonuje
switcha, PCS ani fizycznego board top.** Źródło DDR/CPU jest dla Kasli v1.1
XC7A100T, podczas gdy switch jest projektem Kasli DIOT XC7A200T. Wspólny target,
clock/reset, przypięty zestaw HDL switcha, zasoby i piny wymagają osobnej
integracji SoC. Historyczne testy KD11 z wyłączonym portem CPU nie zaliczają
tego połączenia. Nie zmieniono RTL ani usług projektu switcha.

Oddzielnie raportujemy:

| Etap | Co rzeczywiście sprawdza |
|---|---|
| Link RV32 | ELF aplikacji z C++/lwIP/ewentualnie ESPHome, bez startu CPU |
| Symulacja host+RTL | prawdziwe lwIP/ESPHome i odczyty prawdziwego SCF6 RTL; bez MAC/PHY/switcha |
| Symulacja SRAM MAC | pakowanie bajtów, deskryptory, Wishbone i stalls granicy CPU; bez stosu i forwarding |
| Elaboracja SoC | połączenia CPU/DDR/MAC/fabric i wygenerowane CSR, bez syntezy/P&R |
| Pełny SoC/switch i HIL | NOT_RUN |

## Odtworzenie

Ciężkie zadania kierować według aktualnego globalnego AGENTS.md na S10 przez
HP. W tym zadaniu przypięte `hp-z2` zwróciło `No route to host`; REST S10 nie
ma akceptacji. Użyto Della `.20`, z przypiętym aliasem klucza hosta `.7` oraz
zweryfikowaną nazwą/MAC `e4:54:e8:65:f9:fa`, w świeżym katalogu NVMe4.
Nie użyto local-test, nie ruszano cudzych jobów, GPU ani usług.

Potrzebne źródła i piny: `firmware/kasli-runtime/sources.lock.json`,
źródło targetu SMP4 o SHA-256 `c7cc88b07a7e26948b954162d7df785a8523894575e8a4bbab1d2792470ad360`,
jego vendor pythondata CPU/software, kwalifikowany katalog RNG-RPI/Kasli
z referencyjnym `kasli.py`, Migen/MiSoC/LiteX/LiteDRAM/LiteICLink/LiteEth,
ESPHome core i oficjalny lwIP. Nie kopiować venv, sekretów ani całych home.

Dokładny lokalny snapshot wejść jest w `work/runtime-inputs.tar` (133406720 B),
SHA-256 `58cf677eab05c249ab5fd3844ef64ecde9d92a1fb6030f20cd24bb4a1930c107`;
na Dellu w `JOB_DIR/deps/runtime-inputs.tar`. Publiczny checkout nie zawiera
tego archiwum ani referencyjnego targetu Kasli. Odtworzenie wymaga wskazanych
wejść; nie zadeklarowano clean-build wyłącznie z publicznego checkoutu.
ESPHome pochodzi z `https://github.com/esphome/esphome.git` i commita w locku.

Przykład w izolowanym workspace workera ze skonfigurowanymi zależnościami:

```sh
export KASLI_TESTER=/path/to/rng-reference
export PYTHONPATH="$PWD/src:$PWD/work/python-deps"
python3 tools/build_kasli_runtime_soc.py \
  --source /path/to/smp4-reference/target.py --output work/runtime-soc
python3 tools/build_kasli_runtime.py --lwip /path/to/lwip \
  --sdk work/runtime-soc --litex /path/to/litex \
  --tool-prefix /path/to/xpack/bin/riscv-none-elf- \
  --profile-id 0x1df041975dc4d890 --output work/runtime-rv32
# Minimalne ESPHome: te same argumenty plus --esphome /path/to/pinned/esphome
# Hostowa symulacja: --host zamiast --sdk/--litex/--tool-prefix.
python3 tools/test_kasli_runtime_network.py \
  --binary work/runtime-host/runtime-host --output work/runtime-network.json
python3 tools/test_kasli_cpu_mac.py --upstream /path/to/upstream \
  --output work/mac-boundary.json
# Wymagany fragment audytu legacy STM (publiczne źródło, bez zmian upstream):
git -C references/stm-gateware show \
  46f14f81d6a29c664f72d8c7373f4d346b43970d:stm_sys_board_hdl.py \
  > evidence/tpr-stm_sys_board_hdl.py
python3 tools/test_all.py
```

`--profile-id` jest hintem snapshotu konfiguracji dla SCF6, nie odczytanym
identyfikatorem gateware. Wartość odtworzyć z `runtime-soc.json`; przykład
nie stanowi profilu fizycznego. Build używa faktycznego generated SDK i
odrzuca niezgodność ABI firmware/SoC przy kompilacji.

Przy obecnym fallbacku polecenia wykonuje
`~/.local/bin/dell-build-slot -- ~/.local/bin/dell-cad-env openfpga ...`,
bez dodatkowego flock. Exit 75 oznacza zajęte zasoby. Pełny finitywny recipe
z parametrami dla tego joba: `tools/run_kasli_runtime_job.py --job JOB_DIR --regression`;
każda próba ma osobny katalog, log, exit code i rzeczywiste accounting.
Wyniki pobrać na kontroler. Kopia HP pozostaje oczekująca przy braku łączności;
wyniki lokalne nie są dowodem odbioru na HP.

## Decyzja o dwóch rdzeniach

Pozostaje jeden hart. Zmierzone wielkości linkera są zasobami programu;
latencje host+interpretowany RTL nie są czasami wykonania Kasli. Bez pomiarów
RV32 pod obciążeniem nie ma podstaw do uruchomienia drugiego rdzenia.

Następny odbiór wymaga zgodnego BIOS-u i zidentyfikowanego SoC: najpierw C++
ARP/UDP/TCP i fabric, potem minimalne ESPHome. Zmierzyć rzeczywisty heap/stack,
czas pętli p50/p99/max, jitter timerów, watchdog po zablokowaniu aplikacji,
liczby ramek/drops i watermark kolejek przy RX burst/TX stalls/interlock.
Sam switch ma osobne próby forwarding przy zatrzymanym lub resetowanym CPU.
Dopiero przy wykazanej potrzebie: kontekst komunikacji produkuje ograniczone
wiadomości do właściciela fabricu/ESPHome, nigdy nie wywołuje komponentów ani
MMIO; wymagane są sprawdzone SPSC, release/acquire, model spójności cache,
osobne stosy i boot drugiego harta. Obecna Queue jest jawnie single-context.
