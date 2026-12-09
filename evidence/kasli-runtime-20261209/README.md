# Task 2 — Kasli runtime: wyniki 2026-12-09

**Odbiór na Kasli: NOT_PASSED.** Brak uruchomienia RV32/BIOS, wspólnego
fizycznego SoC ze switchem, nowej syntezy/P&R i HIL. Nie wykonywano operacji
na płytach ani instrumentach; nie sprawdzano ich bieżącego stanu.

Kod kompilacji i testów runtime'u: `595090cda3097495bf3b375cf8f940474a0f413d`.
Końcowa regresja: `ae912b45ca5122bfac4f047d799141a266fddfe5`. Firmware/HAL i jego nagłówki
(25 plików) są identyczne z testowanym snapshotem kompilatora.
Weryfikacja 148 plików kodu/inputów na workerze: [PASS](integrity.json).
Przypięty SCF6: `3d0e9d9`, ABI `0x00020000`; brak konkurencyjnego ABI.

| Etap | Bieżący wynik |
|---|---|
| Link RV32 C++/lwIP i C++/lwIP/ESPHome | PASS, osobne ELF/BIN; nie uruchomione na CPU |
| C++ host + rzeczywisty lwIP + rzeczywisty RTL SCF6 | PASS: ARP, TCP echo, status UDP, odrzucenie złego żądania/sumy IPv4 |
| Minimalne ESPHome | PASS na hoście: App.setup/loop, 30 wywołań interwału Heartbeat, ta sama sieć/fabric |
| Finite burst | Dla każdej aplikacji 32/32 unikalne odpowiedzi, 37 odczytów RTL, 0 zapisów; brak kwalifikacji ciągłego strumienia |
| LiteEth SRAM MAC, osobna symulacja | PASS: TX/RX 60, 61, 1514 B; losowe stalls TX, byte-exact scoreboard |
| CPU/DDR/MAC/fabric SoC | HDL elaboration PASS; logical CPU streams, switch/PHY nie podłączone |
| tools/test_all.py | PASS: 81 Python/native/RTL, 6+4 Rust, stdio build, audyt źródeł i 8-slotowy wire test |
| Wykonanie RV32 / fizyczna sieć / HIL | NOT_RUN |

Symulacja MAC dodaje cztery nieużywane wyjścia odczytu do write-only portów
RAM, ponieważ przypięty Migen nie potrafi ich obniżyć w interpreterze. Nie
zmienia danych/pamięci ani upstream. Ten test nie kwalifikuje switcha,
PHY, stosu TCP/IP ani całego SoC. Test sieci nie zawiera MAC-a/PHY/switcha.

| Obraz RV32 | text/rodata B | data B | BSS B (z heap reserve 256 KiB) | BIN B |
|---|---:|---:|---:|---:|
| C++ | 65152 | 128 | 322848 | 65280 |
| ESPHome | 73016 | 144 | 322968 | 73160 |

Osobna rezerwa stosu: 32768 B. Nie zmierzono targetowego high-water mark,
CPU load, jitteru ani zasobów FPGA po syntezie. Wyniki hostowe:

| Aplikacja | Obiegi | max obiegu µs | Przekroczenia 10 ms | Software drops | Heartbeat |
|---|---:|---:|---:|---:|---:|
| C++ | 133019 | 271482 | 33 | 0 | 0 |
| ESPHome | 135891 | 261607 | 33 | 0 | 30 |

To czas hosta z interpretowanym RTL/Etherbone, nie czas RV32/Wishbone na
FPGA ani dowód działania watchdoga. Software drops nie obejmują fizycznych
liczników MAC. Pozostawiono jeden hart; brak podstaw do decyzji o dwóch.

## Nieudane próby i naprawy

Zachowano wszystkie 10 prób dispatchu obliczeń
(51 etapów, 19 nieudanych etapów) w
[accounting](accounting.json), [CSV](accounting.csv) i [pełnych logach](attempt-logs.tar.gz).
Są tam błędy API LiteX/wyboru gotowej netlisty, brak deklaracji sys_now,
linkowania C++/portu ESPHome i błędy harnessu. Brak maski ważności bajtu
w granicy MAC był rzeczywistym błędem adaptera; poprawka przeszła świeży test.
Pierwsze 128 zapytań/3 s nie zmieściło się w limicie symulacji (17 odpowiedzi
w tym oknie); nie zaliczono tego jako PASS ani testu throughput.

Pierwszy pełny runner przerwał regresję po 300 s. Kolejna regresja dała
80/81 oraz brak pliku tpr w audycie. Uzupełniono publiczny input z commita
`46f14f81d6a29c664f72d8c7373f4d346b43970d` (SHA w summary), a test dwóch
fabriców ogranicza teraz postęp przez 4096 cykli RTL z dodatkowym 180 s
limitem harnessu, zachowując wszystkie porównania liczników/tagów/błędów.
Końcowe 81/81 zakończyło się po 335.508 s. Czas hosta nie kwalifikuje timingu FPGA.
Najwcześniejsze niezatwierdzone próby nie mają pełnego manifestu source tree;
pozostają rzeczywiste komendy/logi i znany bazowy source/target, nie fikcyjne hashe.

## Odtworzenie i artefakty

[Procedura i ograniczenia runtime'u](../../docs/KASLI_RUNTIME.md),
[hashe obrazów i zakres wyników](summary.json),
[manifest kompilacji](compiled-sources.json), [manifest regresji](regression-sources.json).
Dokładne komendy kompilatora i hashe źródeł: [C++](rv32-cpp-build.json),
[ESPHome](rv32-esphome-build.json). Artefakty lokalne:
`work/kasli-runtime-results/20261209T204159.579982Z/rv32-*/runtime.elf` i `.bin`;
na Dellu ten sam podkatalog pod `JOB_DIR/results`. Nie są obrazami do programowania.

S10 przez HP było niedostępne ([bieżąca próba](hp-controller-check.json));
użyto przypiętego Della `.20` z potwierdzonym MAC i kanonicznymi slotami.
Łączne rzeczywiste obliczenia, z nieudanymi etapami:
0.323589 CPU-h,
peak child RSS 180420 KiB.
Czas transferu/oczekiwania/monitoringu nie jest czasem obliczeń ani pracą osobistą.
Dane odebrano na Optiplex. Kopia na HP pozostaje **PENDING**, nie jest zaliczona.

Kryterium odbioru wymaga dopiero wykonania C++ i ESPHome na jednym zatwierdzonym
SoC/PCB, zgodnego BIOS-u, fizycznej sieci przez CPU MAC/switch oraz transakcji
fabricu. Kasli v1.1/100T z referencji DDR nie jest Kasli DIOT/200T switcha.
Zabezpieczenia wyjść muszą działać niezależnie od runtime'u; poziomy fizyczne
i obwody zewnętrzne pozostają do niezależnego HIL. RTIO poza zakresem.
