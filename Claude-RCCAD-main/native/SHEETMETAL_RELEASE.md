# RCCAD Desktop 0.5.113 — poprawka: obraz (kontury) na klikniętej ścianie

- Naprawiony błąd „too many values to unpack”: przy trybie konturów kliknięcie ściany obiektu kończyło się komunikatem zamiast obrysu. Kontury dopasowują się teraz do rozmiaru ściany i leżą na jej środku (tak samo jak obraz).

# RCCAD Desktop 0.5.112 — pojemniki z gwintem, obraz dopasowany do ściany

- **Nowe narzędzie: Bryła → Pojemniki z gwintem.** Generator okrągłego pojemnika z wieczkiem zamykanym prawdziwym gwintem (dwie bryły B-Rep): średnica, wysokość podstawy i wieczka, grubość ścianki i dna osobno dla podstawy i wieczka, wybór, która część jest nakrętką, rodzaj gwintu (trójkątny 60°, trapezowy, okrągły, butelkowy, słoikowy płytki), skok, wysokość gwintu, kierunek (prawy / lewy), gwint wielokrotny, luz do druku 3D, tekstura (radełko, plaster miodu, kropki, piramidki, łuski, trójkąty) na podstawie i/lub wieczku, układ (obok siebie / zamknięty / rozsunięty) i położenie. Gwint dopasowuje się do średnicy pojemnika, więc nie ma ograniczenia średnicy.
- Zwoje obu części są ustawione w fazie (wieczko od razu się nakręca); sprawdzone na wszystkich profilach, obu rolach nakrętki, gwincie lewym i wielokrotnym: po zamknięciu części nie przecinają się. Gdy ścianka podstawy jest za cienka pod czop, pod jego ramieniem grubieje stożkiem 45° (bez podpór w druku).
- Ograniczenia: tekstura pojawia się po zatwierdzeniu (podgląd jest bez niej), a jej liczenie trwa kilkanaście sekund (radełko na obu częściach ok. 20 s). Wszystkie zwoje są prawdziwe, więc podgląd gwintu liczy się 1-3 s.
- **Obraz-podkład: kliknięcie ściany obiektu dopasowuje rozmiar obrazu do ściany.** Przy opcji „Wskaż na polu roboczym” obraz mieści się w prostokącie opisanym na ścianie (z zachowaniem proporcji) i leży na jej środku. Płaszczyzny XY / XZ / YZ działają jak dotąd (rozmiar z okna ustawień).
- Cięcie wielu elementów tekstury po powierzchni walca (0.5.111): tolerancja kontroli objętości poluzowana do 0,005 %, żeby poprawne wyniki z gwintem nie wpadały w wolną ścieżkę.

# RCCAD Desktop 0.5.111 — szybsza tekstura na walcu, brak procesów po zamknięciu

- **Zamknięcie programu kończy wszystkie procesy liczące.** Na Windows proces liczący nie wykrywał końca programu (numer rodzica nie zmienia się po jego zamknięciu), więc zostawał w tle i blokował folder programu przy podmianie wersji. Teraz proces czeka na uchwyt rodzica, program przy zamknięciu kończy siłą także procesy w trakcie liczenia, a po zamknięciu okna proces główny kończy się od razu (bez wątków w tle).
- **Tekstura na walcu liczy się kilka razy szybciej** (plaster miodu, 453 elementów na walcu z gwintem w środku: 52 s → 17 s). Przyczyną był boolean liczony na całej bryle: wewnętrzne ściany (gwinty) były sprawdzane z każdym elementem wzoru. Teraz wycięcie robi się na cienkiej warstwie przy powierzchni i skleja z resztą (kontrola objętości i poprawności, a w razie niezgodności wraca zwykła metoda).
- Tryb dopasowania **„Wypełnij całą powierzchnię”** sięga krawędzi ściany (bez pasa marginesu 1 mm przy brzegach). W trybie „Dokładny rozstaw” margines dalej obowiązuje - ustaw go na 0, żeby wzór sięgał brzegu.
- Sprawdzone na bryłach z projektu: tekst wycięty w bryle z teksturą (ok. 6 s) i fazowanie krawędzi działają poprawnie (ok. 8 s przy 2600 ścianach).

# RCCAD Desktop 0.5.105 — szybszy Zwój

- **Zwój liczy się kilka razy szybciej**: spiralę do operacji na bryle (Połącz / Wytnij / Wspólna) program dzieli na pojedyncze obroty zamiast jednej długiej helisy - czas rośnie teraz prawie liniowo z liczbą obrotów (pomiar: 20 obrotów 6 s → 2,2 s, 40 obrotów 21 s → 4,6 s, 10 obrotów 1,8 s → 1,2 s na wycięciu w walcu).
- **Zatwierdzenie nie liczy drugi raz**: gdy podgląd jest gotowy i nic się nie zmieniło, Zastosuj / Enter używa wyniku z podglądu.
- Zwój, którego oś leży dokładnie na powierzchni walca (styczny), przestał kończyć się błędem „niepoprawna geometria” - czyszczenie ścian, które w tym układzie się wysypywało, jest teraz pomijane.
- Ograniczenia: bardzo wiele obrotów (kilkadziesiąt i więcej) na dużej bryle nadal liczy się kilka sekund; Rowkowanie (pierścienie) było i jest szybkie. Zwój „Nowa” (sama spirala) bez bryły liczy się jak dotąd.

# RCCAD Desktop 0.5.104 — nowe sterowanie myszą: prawy obraca, lewy zaznacza obszar

- **Prawy przycisk** (przytrzymany i przesuwany) obraca widok kamery w różnych płaszczyznach - przejął zadanie lewego. **Kółko** bez zmian: przytrzymane i przesuwane przesuwa widok w płaszczyźnie ekranu (Shift + lewy też przesuwa).
- **Lewy przycisk** przytrzymany i przesuwany rysuje obszar zaznaczenia jak w Fusion 360: od lewej do prawej (niebieska ramka, okno) zaznacza obiekty w całości wewnątrz, od prawej do lewej (zielona przerywana, przecięcie) także te, których obszar tylko dotyka. Zaznaczone obiekty zachowują się jak po pojedynczym kliknięciu (obiekt z grupy zaznacza grupę; Ctrl dodaje do zaznaczenia; pusty obszar czyści zaznaczenie). Zwykłe kliknięcie działa jak dotąd.
- Ograniczenia: obszar działa tylko w zwykłym zaznaczaniu (nie w narzędziach, szkicu, wyborze płaszczyzny i krawędzi); zasłonięcie przez inne obiekty nie jest brane pod uwagę (zaznaczają się też obiekty schowane za innymi); ukryte, zablokowane i płaszczyzny odsunięte są pomijane. Przyciski Obracaj / Przesuwaj na pasku nadal pozwalają nawigować lewym przyciskiem.

# RCCAD Desktop 0.5.103 — strzałki w Zwoju i Płaszczyźnie odsuniętej, granice bez błędów

- **Płaszczyzna odsunięta** stoi teraz w zakładce Szkic za Wyrównaniem szkicu, ma nową ikonę (dwie równoległe płaszczyzny i dwustronny wymiar odległości - nie myli się z ikoną nowej płaszczyzny). Po wskazaniu płaszczyzny na polu roboczym pojawiają się strzałki: pomarańczowa przesuwa płaszczyznę (odległość), zielona zmienia rozmiar wyświetlanego kwadratu; wartości w panelu idą za myszką. Odsunięcie działa też od powierzchni zakrzywionych (walec, stożek, kula, powierzchnie swobodne): płaszczyzna powstaje jako styczna w klikniętym punkcie, z normalną na zewnątrz bryły.
- **Zwój**: strzałki do ustawiania parametrów myszką w czasie rzeczywistym - średnica (niebieska), obroty / liczba rowków (pomarańczowa na końcu osi), skok / rozstaw (fioletowa), wielkość przekroju (zielona); podgląd liczy się na bieżąco.
- **Zwój - granice zamiast błędów**: wymiar, który przekroczy granicę, zatrzymuje się na najmniejszej albo największej dozwolonej wartości (skok nie mniejszy niż wysokość przekroju, średnica nie mniejsza niż przekrój, przekrój nie większy niż średnica i skok, obroty w zakresie, liczba rowków całkowita). Gdy jakiegoś wymiaru nie da się policzyć, zostaje ostatni poprawny podgląd (zwój nie znika z bryły). Zwój niedotykający bryły nie jest już błędem: w panelu pojawia się podpowiedź.

# RCCAD Desktop 0.5.102 — diagnostyka zawieszeń i awarii

- **activity.log zapisuje ciężkie operacje**: przed każdą operacją (wyciągnięcie, wycięcie, operacje logiczne itd.) i podglądem na żywo (najwyżej co 2 s) wpis „co liczymy | model (liczba brył wg rodzaju, trójkąty) | zaznaczone | pamięć programu w MB”, a po zakończeniu czas liczenia i wynik (ok / błąd). Po zawieszeniu i nagłym zamknięciu widać więc, jaka operacja się zaczęła i ile pamięci zajmował program. Koszt: jedna linijka na operację, bez przeliczania geometrii.

# RCCAD Desktop 0.5.101 — narzędzia ZWÓJ i PŁASZCZYZNA ODSUNIĘTA, szerszy widok domowy

- **Nowe narzędzie PŁASZCZYZNA ODSUNIĘTA** (zakładka Szkic): nowa płaszczyzna odniesienia równoległa do wskazanej płaszczyzny (XY / XZ / YZ), płaskiej ściany bryły albo innej płaszczyzny odniesienia (łańcuch odsunięć), odsunięta o zadaną odległość (ujemna albo „Odwróć kierunek” - w drugą stronę). Pod kursorem podświetla się to, co zostanie wybrane; podgląd na żywo; opcja „Od razu zacznij szkic”. Płaszczyzna to obiekt na liście Obiekty → Płaszczyzny (półprzezroczysty kwadrat o ustawianym rozmiarze; ukrywanie, blokowanie, usuwanie), zapisuje się w projekcie, można na niej szkicować (narzędzie Szkic wybiera ją jak płaszczyznę XY), nie zasłania brył przy klikaniu i nie trafia do eksportu. Krok historii „Płaszczyzna odsunięta”: odsunięcie od innej płaszczyzny odniesienia podąża za nią przy przeliczaniu, a od ściany bryły zapamiętuje jej położenie z chwili tworzenia.

- **Widok domowy** (domek przy kostce): kamera oddala się tak, by w oknie była cała siatka robocza (i bryły, gdy są większe), z zapasem, ale bez skrajnego oddalenia (siatka dużo większa od brył nie oddala widoku bez końca).
- **Nowe narzędzie ZWÓJ** (zakładka Bryła): spirala (sprężyna, gwint śrubowy) albo rowkowanie (osobne pierścienie, nie spiralne) jako prawdziwa bryła B-Rep. Pola: rodzaj, operacja (Nowa / Połącz / Wytnij / Wspólna), typ jak w wyciągnięciu (jedna strona / symetrycznie / dwie strony), średnica, obroty (w rowkowaniu: liczba rowków), skok (rozstaw), kierunek obrotu, kształt przekroju (okrągły, kwadratowy, prostokątny, trójkątny, trapezowy), wielkość, położenie (przesunięcia, obrót początku, odwrócenie osi). Okno ma suwak. Najpierw wskazujesz bryłę (podświetla się pod kursorem), potem płaszczyznę albo ścianę, na której zwój leży na płasko; klik w ścianę walcową ustawia oś zwoju na osi walca i średnicę. Wytnij wprowadza zwój w głąb bryły. Podgląd wyniku na żywo, krok historii „Zwój” / „Rowkowanie”.
- Ograniczenia: położenie zwoju zapisuje się w kroku jako współrzędne (zmiana ściany we wcześniejszym kroku nie przesuwa zwoju); skok musi być większy od wysokości przekroju (program zgłasza to komunikatem); operacje na helisie liczą się z tolerancją 1e-4 mm.

# RCCAD Desktop 0.5.100 — usunięcie szkicu zostawia bryły; tryb bezpieczny

- **Usuwanie szkicu z Obiektów**: znika sam szkic i jego własne kroki w historii, a bryły, siatki i inne obiekty utworzone z tego szkicu zostają (ich kroki w historii stają się zamrożonym wynikiem, już bez powiązania ze szkicem). Wcześniej usunięcie szkicu usuwało też wyciągniętą z niego bryłę.
- **Tryb bezpieczny domyślnie włączony w Windows (tymczasowo)**: silnik liczy na jednym wątku, żeby sprawdzić, czy awarie pamięci (0xc0000374) pochodzą z równoległego liczenia. Operacje logiczne na dużych bryłach mogą być wolniejsze. Pełną prędkość przywraca pusty plik `fast.txt` w `%LOCALAPPDATA%\RCCAD` (albo zmienna `RCCAD_SAFE=0`). Gdy znajdziemy przyczynę, opcja zostanie usunięta.

# RCCAD Desktop 0.5.98 — miękki obrys konturów obrazu

- **Obrys konturów**: nowy suwak **Gładkość** w oknie obrazu (domyślnie 70%). Kontur jest wygładzany bez kurczenia (schodki po pikselach znikają, narożniki dostają łagodne zaokrąglenie), a szkic powstaje jako gładka krzywa zamknięta (spline) zamiast łamanej z ostrymi odcinkami. 0% = jak dotąd łamana. Pole i wielkość obrysu zostają praktycznie te same (różnica pola < 6% w teście). Uproszczenie ustala odstęp punktów, przez które przechodzi krzywa.

# RCCAD Desktop 0.5.97 — Wklej obraz z Windows, Przesuń po wklejeniu

- **Wklej obraz**: obraz skopiowany w Windows (zrzut ekranu, obraz z przeglądarki albo plik obrazu skopiowany w Eksploratorze) wklejasz na polu roboczym prawym przyciskiem → **Wklej** albo **Ctrl+V**. Otwiera się okno ustawień jak przy imporcie obrazu, potem wskazujesz płaszczyznę.
- **Pierwszeństwo ostatniego skopiowanego**: jeśli po skopiowaniu obrazu skopiujesz obiekt w programie, Wklej wstawia obiekt; obraz wraca do gry dopiero po ponownym skopiowaniu go w Windows.
- **Wklejony obiekt od razu z Przesuń**: po Wklej (obiekty z programu, także obrazy) włącza się narzędzie Przesuń z zaznaczoną kopią, żeby od razu ją ułożyć.

# RCCAD Desktop 0.5.96 — poprawki Sieci i obrazów

- **Sieć**: po operacji na zewnętrznych ścianach bryły nie ma już odznaczonych ścianek - sieć była przycinana do obwiedni z naddatkiem 0,001 mm, który zostawiał cienki pasek (i drobne ścianki) na zewnątrz; teraz obwiednia jest dokładna (plik siatka.rccadx: 26 ścianek zamiast 46, obwiednia bryły bez zmian).
- **Sieć**: linia szkicu pod kursorem podświetla się (cały szkic, który kliknięcie wybierze), więc widać, na co się najeżdża.
- **Skaluj obraz usunięte** z programu (zakładka Pomiary). Rozmiar obrazu zmienia zwykłe **Skalowanie** (skala jednakowa; obraz zmienia szerokość i wysokość), a położenie - Przesuń / Obróć.
- **Okno obrazu** (import i zębatka w Obiektach): pola Szerokość, Uproszczenie i „Pomijaj kontury krótsze niż” mają działające przyciski [−] / [+] (wbudowane strzałki nie reagowały).

# RCCAD Desktop 0.5.95 — naprawa uruchamiania (IVtkOCC_Shape) i diagnostyka

- **Naprawa startu**: błąd „cannot import name IVtkOCC_Shape from OCP.IVtkOCC” (gdy vtk nie ładuje się w spakowanym programie moduły OCP.IVtk* były puste) — symbole są teraz uzupełniane ze skompilowanego OCP przed importem cadquery; przyczyna niedostępności vtk trafia do activity.log.
- Zawieszenie podczas startu (ekran „Uruchamianie…”, okno się nie tworzy) zostawia teraz stosy wszystkich wątków w crash.log (po 25 s, a po starcie okna po 8 s), a activity.log zapisuje fazy: ładowanie modułów, budowa okna, okno gotowe. Funkcje bez zmian względem 0.5.94.

# RCCAD Desktop 0.5.94 — Obraz jako podkład do szkicu, SIEĆ i poprawki (jedno wydanie z 0.5.93)

- **Importuj obraz** (Biblioteka → Importuj obraz albo Importuj z plikiem PNG / JPG / BMP / GIF / WEBP / TIFF): okno ustawień (tryb: **Oryginał**, **Odcienie szarości**, **Obrys konturów**; szerokość, przezroczystość, płaszczyzna), potem wskazujesz płaszczyznę na polu roboczym (XY, XZ, YZ albo płaska ściana bryły) i obraz się na niej układa. **Obrys konturów** tworzy z rysunku szkic (zamknięte kontury z podglądem progu, uproszczeniem i filtrem drobnych plamek).
- **Okno Obiekty**: nowa grupa **Obrazy**; obraz zaznacza się tylko tam (nie przeszkadza przy rysowaniu); **zębatka** obok oka otwiera okno startowe obrazu (zmiana trybu, płaszczyzny, rozmiaru, przezroczystości); Przesuń i Obróć działają na zaznaczonym obrazie.
- **Wydajność**: obraz to jedna tekstura rysowana pod siatką i szkicami (bez wybierania, przyciągania, przekrojów); dane trafiają na kartę graficzną raz, pamięć procesora jest zwalniana, przesuwanie to sama macierz. Piksele zapisują się w projekcie jako images/<skrót>.png.
- Z 0.5.93 (nie wydane osobno): **SIEĆ** (Edycja), pierścienie nachylenia cięcia na bryle (Przetnij bryłę), Shift przy prostokącie daje kwadrat, osie współrzędnych kończą się na brzegu siatki, czytelny komunikat w symulacji kół zębatych.

# RCCAD Desktop 0.5.93 — SIEĆ, nachylenie cięcia na bryle, Shift = kwadrat, osie do rozmiaru siatki

- **SIEĆ** (Edycja): ścianki prostopadłe do płaszczyzny szkicu z linii, idą w głąb bryły, końce linii dochodzą do bryły, a ścianka wypełnia tylko prześwit (nie wchodzi w materiał). Profil: klik w linię szkicu, Ctrl / Shift dokłada kolejne (siatka), ponowny klik zdejmuje. Grubość, strona (symetrycznie / jedna / druga), zakres (do następnej ściany / przez całość / na głębokość), odwrócenie kierunku, wydłużanie krzywych do bryły. Podgląd na żywo, krok historii „Sieć”.
- **Przetnij bryłę**: pierścienie A i B na narzędziu cięcia w widoku (przeciąganie zmienia nachylenie płaszczyzny; kąty zgodne z polami w oknie).
- **Szkic**: Shift przy rysowaniu prostokąta / prostokąta od środka / elipsy daje równe boki (kwadrat, okrąg).
- **Pole robocze**: osie współrzędnych kończą się na brzegu siatki (nie ±1000 mm).
- **Symulacja kół zębatych**: brak błędu przy obiekcie, który nie jest kołem z generatora (czytelny komunikat).

# RCCAD Desktop 0.5.92 — Zbiorcze wydanie: usuwanie czyści historię, osobne Zaokrąglenie i Faza, przecinanie, dolny pasek

- **Usuwanie obiektu**: obiekt znika także z historii razem ze wszystkimi krokami, które dotyczyły tylko jego (utworzenie, przesunięcia, zaokrąglenia, kolor...); dalsze kroki są przeliczane. Kroki wspólne z innymi obiektami (np. suma) zostają, a obiekt jest wtedy usuwany zwykłym krokiem. Całość można cofnąć strzałką historii.
- **Zakładka Edycja**: „Edytuj bryłę” rozdzielone na dwa narzędzia z własnymi ikonami: **Zaokrąglenie** i **Faza**.
- **Istniejące zaokrąglenia / fazy**: klik zaznacza kolejne bez Shift (ponowny klik odznacza); rozmiar, zmiana i Delete działają na wszystkie zaznaczone naraz (jeden krok historii).
- **Wartość przed wyborem krawędzi**: rozmiar wpisany przed zaznaczeniem krawędzi zostaje (nie wraca do 1 mm).
- **Przetnij bryłę**: okno z suwakiem, nachylenie płaszczyzny cięcia (kąty A i B ze strzałkami ◀ ▶), luz do druku 3D przy łącznikach.
- **Mysz nad okienkami** nie obraca widoku (opcje, Obiekty, paski).
- **Dolny pasek**: mniejsze przyciski (30 px) i zwijanie ‹ / ›.

# RCCAD Desktop 0.5.91 — Przetnij bryłę: przewijanie, nachylenie cięcia; blokada obracania nad okienkami; mniejszy, zwijany pasek

- **Przetnij bryłę**: okno ma suwak (przyciski Zastosuj / Zamknij zawsze na dole), więc widać wszystkie opcje, także łączniki i luz do druku 3D (pole „Luz (mm)” pojawia się po zaznaczeniu „Połącz części łącznikami”).
- **Nachylenie płaszczyzny cięcia**: dwa kąty (A, B) z polami i strzałkami ◀ ▶ (co 5°); strzałka w widoku i podgląd podążają za nachyleniem. Działa dla cięcia płaszczyzną i ścianą.
- **Mysz nad okienkami**: wciśnięty lewy przycisk, kółko i dwuklik nad dowolnym okienkiem (opcje, Obiekty, paski) nie obracają ani nie przybliżają już modelu.
- **Dolny pasek** (przesuń, obróć, siatka, perspektywa, historia, skróty): mniejsze ikony (30 px) i przycisk ‹ / › do zwijania paska.

# RCCAD Desktop 0.5.90 — Poprawki: Dopasowanie szkicu, łączniki symetryczne, wyrazistość siatki, rysunek z gwintem

- **Dopasowanie szkicu**: prawdziwa przyczyna błędu „szkice w różnych płaszczyznach” - szkice w tej samej płaszczyźnie były porównywane po nazwie / kierunku osi U (np. 'XY' kontra ramka po obrocie). Teraz płaszczyzna jest rozpoznawana geometrycznie (normalna + odsunięcie), więc Nożyczki, Połącz szkice i pozostałe narzędzia widzą oba szkice razem. Test: dwa prostokąty → Dopasowanie → obrót 45° → Połącz.
- **Łączniki w „Przetnij bryłę”**: rozstaw zawsze symetryczny względem środka przekroju (jeden łącznik dokładnie na środku); wpisana ilość jest respektowana, o ile łączniki mieszczą się bez nachodzenia (inaczej o jeden mniej, nadal symetrycznie).
- **Siatka**: wyraźniejsze, ciemniejsze linie przy maksymalnej wyrazistości (domyślnie 60%).
- **Rysunek techniczny z rzeczywistym gwintem**: rzut gwintu przez siatkę zamiast wolnego HLR (z minut do ok. sekundy).

# RCCAD Desktop 0.5.89 — Ustawienia siatki, skróty klawiszowe, mniejszy dolny pasek

- **Siatka**: strzałka przy ikonie „Pokaż / ukryj siatkę” otwiera okno z suwakami wyrazistości i gęstości oraz polami wymiaru siatki (domyślnie 220 × 220 mm). Zmiany widać na żywo; „Zastosuj” zapisuje (Ustawienia/grid.json), zamknięcie w inny sposób cofa. Siatka jest prostokątem o zadanym wymiarze z podpisami co 10 mm na dwóch krawędziach.
- **Dolny pasek**: ikony Przesuń / Obróć / Siatka / Perspektywa / Historia mają rozmiar ikon obok kostki płaszczyzn (40 px); nowa ikona klawiatury.
- **Skróty klawiszowe**: okno z listą funkcji wszystkich zakładek (najechanie zaznacza, klik + klawisz przypisuje, Delete usuwa); zapis w Ustawienia/shortcuts.json. Skróty nie kolidują z klawiszami programu ani ze sobą i są nieaktywne przy wpisywaniu danych (pola tekstowe i liczbowe, wymiar, okna).

# RCCAD Desktop 0.5.88 — Łączniki w „Przetnij bryłę”, przerywanie zbędnych obliczeń

- **Przetnij bryłę → Łączniki** (cięcie płaszczyzną / ścianą, „Obie części”): kołek okrągły, czop kwadratowy i sześciokątny, wpust prostokątny, jaskółczy ogon, osobny kołek (gniazda w obu częściach). Ilość i rozmiar – Auto (z kształtu przekroju) albo ręcznie; wybór strony męskiej (bolec) i żeńskiej (gniazdo); „Dopasuj luz do druku 3D” powiększa gniazda o luz. Podgląd na żywo.
- **Rysunek techniczny**: zamknięcie okna albo zmiana ustawień przerywa liczenie rzutów w tle; te same ustawienia nie liczą się drugi raz; przy otwartym rysunku nie ruszają przygotowania „na zapas” (siatki historii, rozwinięcia blach).
- **Esc / Anuluj** przy operacji liczonej w procesach naprawdę przerywa liczenie (procesy startują od nowa), zamiast dokańczać je w tle.

# RCCAD Desktop 0.5.87 — Szybki rysunek z STL, gwinty spożywcze, Dopasowanie walców, poprawka szkicu

- **Rysunek z STL**: rzut siatki liczony na buforze id/głębi (szybki), linie łączone w długie polilinie (setki zamiast dziesiątek tysięcy odcinków) – edytor rysunku przestaje się zawieszać.
- **Dopasowanie**: można wskazać powierzchnię walca (wałek ↔ otwór); osie współosiowe, środki się pokrywają także gdy walec jest grubszy od otworu; „Odwróć” i obrót.
- **Gwint**: nowe rodzaje – Rd DIN 405 do Ø200, butelki PET (PCO 1881/1810), szkło GL, GPI 400, Mason/twist-off, „Własny (Ø × skok)” do 200 mm; śruby i nakrętki, liczba zwojów (wejść) oraz **luz do druku 3D** dla każdego rodzaju gwintu. Wartości butelkowe/słoikowe są orientacyjne – sprawdź z wymiarami zamykanego wieczka.
- **Dopasowanie szkicu**: poprawiono przenoszenie szkicu pochyłego (środek ramki leżał poza płaszczyzną) – po obrocie strzałkami szkice leżą w tej samej płaszczyźnie, więc nożyczki, łączenie i inne narzędzia działają.

# RCCAD Desktop 0.5.86 — Rysunek techniczny z siatki STL

- **Błąd:** w narzędziu Rysunek (techniczny i automatyczny) nie dało się wskazać obiektu z pliku STL - klikanie siatki kończyło się komunikatem „Kliknij bryłę albo szkic”.
- **Poprawka:** siatka STL (także z listy Obiekty i z kilku siatek naraz) może być źródłem rysunku. Rzuty liczy nowy algorytm dla siatek (`drawing.mesh_hlr`) zamiast HLR OpenCascade na tysiącach trójkątów: rysowane są krawędzie ostre (kąt > 30°), obrysowe i brzegowe, z liniami ukrytymi (bufor identyfikatorów trójkątów). Wszystkie rzuty, arkusze, wymiary gabarytów i zapis (PDF, DXF, SVG, JPG) działają jak dla bryły. Siatka 30 tys. trójkątów: ok. 0,3 s na rzut.
- Ograniczenia: dla siatek nie ma rozpoznawania okręgów (wymiary średnic, osie otworów) - siatka nie ma powierzchni walcowych; siatki STL nie łączą się w jeden rysunek z bryłami B-Rep (wybierz same siatki albo same bryły); gładkie krawędzie poniżej 30° nie są rysowane.

# RCCAD Desktop 0.5.85 — Faza / zaokrąglenie: największa możliwa wartość, realistyczny podgląd; wartości startowe 1 mm

- **Za duża wartość:** zamiast wyłączać podgląd z komunikatem, program szuka w tle największej możliwej wartości (bisekcja, krok 0,01 mm, sprawdzanie samym OpenCascade), ustawia ją w polu i pokazuje podgląd dla niej („Za duża wartość - ustawiono największą możliwą: X mm”). Zapis do historii używa tej samej wartości.
- **Realistyczny podgląd:** gdy wynik całej bryły jest gotowy (zaraz po zatrzymaniu zmian), bryła pokazuje się już z fazą / zaokrągleniem - zwykłym cieniowaniem i krawędziami - zamiast fioletowej nakładki. Podczas przeciągania działa jeszcze szybki podgląd (fioletowy); kliknięcie, zmiana wartości lub zaznaczenia wraca do trybu wyboru krawędzi.
- **Wartości startowe:** faza i zaokrąglenie 1 mm (było 3 / 2 mm), wyciągnięcie 1 mm (było 10 mm; także druga wysokość).
- Naprawa przy okazji: wynik liczony w tle po podglądzie nie był odbierany (zadanie było usuwane przed dostarczeniem sygnału końca).
- Ograniczenia: zmiana istniejącej fazy / zaokrąglenia (tryb edycji) nadal pokazuje komunikat przy za dużej wartości; wyszukiwanie największej wartości wymaga kilku prób obliczeń, więc przy dużych bryłach trwa dłużej niż zwykły podgląd.

# RCCAD Desktop 0.5.84 — Połączone bryły (Edycja → Połącz) w Dopasowaniu, Wyrównaniu, Twist, Lustrze i Szyku

- **Błąd:** po Edycja → Połącz narzędzia Dopasowanie, Wyrównanie, Twist, Lustro i Szyk działały tylko na klikniętej bryle, a reszta połączenia zostawała na miejscu.
- **Dopasowanie / Wyrównanie:** ta sama macierz położenia jest stosowana do wszystkich brył połączenia (podgląd pokazuje całość); ściana docelowa nie może należeć do przesuwanej grupy (komunikat).
- **Lustro / Szyk:** operacja obejmuje wszystkie bryły połączenia (i grupy, np. szyk „jako jeden element”), jak przy kilku zaznaczonych bryłach.
- **Twist:** jedno pole skręcenia liczone dla wspólnego zasięgu wszystkich połączonych brył, więc złączenia zostają na miejscu (test: wspólna ściana styku pozostaje wspólna).
- Ograniczenia: podgląd na żywo okna Twist pokazuje jeszcze tylko klikniętą bryłę (wynik po Zastosuj obejmuje całe połączenie); połączone bryły skręcone wcześniej osobno trzeba rozłączyć; przy Szyku odstępy liczone względem rozmiaru każdej bryły osobno (jak przy wielu zaznaczonych).

# RCCAD Desktop 0.5.83 — Awaria 0xc0000374: wspólna blokada siatkowania i serializacji kształtów

- **Co pokazują logi (8 awarii):** zawsze ostatnie zdarzenia to podgląd wyciągnięcia i zadanie `_extrude_speculate` w tle, a w zrzutach pracuje wątek kolejki procesów (`_feed`), czasem wątek w kodzie natywnym. Wątek `_warm_history` w zrzutach to tylko śpiący świadek. Wynik 0.5.82 (kopie kształtów) nie wystarczył.
- **Hipoteza:** wątek w tle serializuje (zapis BREP / kopia) kształt, który okno w tej samej chwili siatkuje - siatkowanie zmienia listy reprezentacji krawędzi i triangulacje wspólnych ścian, a odczyt w trakcie zmiany kończy się błędem sterty.
- **Poprawka:** `kernel.OCC_LOCK` - siatkowanie w wątku okna, zapis BREP, kopie kształtów dla procesów i siatkowanie na kopii w tle nie mogą się nakładać. Koszt: okno może chwilę poczekać, gdy w tle trwa serializacja dużego kształtu.
- Ograniczenie: awarii nie udało się odtworzyć poza Windows; jeśli wróci, potrzebny nowy crash.log z 0.5.83.

# RCCAD Desktop 0.5.82 — Awaria 0xc0000374 (uszkodzona sterta): kształty do procesów liczących idą jako prywatne kopie

- **Diagnoza z crash.log (6 awarii z 0.5.7x-0.5.80):** w każdym zrzucie działa zadanie `_warm_history` (przeliczanie siatek historii w tle) oraz wątki `_feed` kolejek procesów liczących, a jeden wątek jest w kodzie natywnym. Kształty wysyłane do procesów są serializowane w wątku `_feed`, gdy okno może w tym samym czasie siatkować te same (wspólne z historią) ściany - OpenCascade podmienia i zwalnia triangulację, a serializacja ją czyta po zwolnieniu.
- **Poprawka:** każdy kształt trafiający do procesu liczącego (`workers._detach`) jest najpierw kopiowany bez siatki w wątku wołającym, więc `_feed` serializuje prywatną kopię. Dotyczy wszystkich wysyłek (siatki, zadania powiązane z procesem, wsady).
- Ograniczenie: to najlepsza zgodna z zrzutami hipoteza, której nie udało się odtworzyć na Linuksie; jeśli awaria wróci, potrzebny będzie nowy crash.log z 0.5.82.

# RCCAD Desktop 0.5.81 — Faza otworu gruszkowego bez uskoku przy łuku

- **Błąd:** na końcu trzonka otworu gruszkowego faza łuku nie schodziła się z fazą prostych boków (uskok). Przyczyna: łuk R 2,49 zamiast stycznego R 2,50 - uskok 0,006 mm z mikro-ścianami, przez co płaska faza wychodziła 1 mm w obszar łuku.
- **Poprawka:** przed fazą / zaokrągleniem konturu z mikro-krawędziami program ścina wystający materiał (<= 0,02 mm) walcem stycznym do prostych (`heal_micro_jogs`). Na pliku użytkownika: mikro-krawędzie 8 -> 0, zmiana objętości 0,23 mm³, faza ciągła wokół całego otworu. Bryła bez takiego uskoku pozostaje nietknięta.
- Uwaga: istniejąca już sfazowana bryła (0974e018) nie zmienia się sama - fazę trzeba zrobić ponownie na bryle przed fazowaniem.

# RCCAD Desktop 0.5.80 — Niepoprawna bryła po fazowaniu otworu: ostrzejsza kontrola wyniku i naprawa przy imporcie STEP

- **Błąd w pliku STEP użytkownika:** program wczytuje plik, ale bryła jest niepoprawna (BRepCheck) - jedna ściana walcowa ma pole 0 i jest „nieorientowalna" (UnorientableShape), a przez nią ramka bryły rośnie o 6 mm poza model (z = -5,75) i objętość jest błędna (35 616 mm³ zamiast ok. 34 940). Ściana leży na otworze gruszkowym w płycie 2 mm, ma wysokość zerową: faza 1 mm od góry i 1 mm od dołu zużywają całą ścianę materiału, a OpenCascade zostawia z niej zdegenerowany kawałek.
- **Poprawka 1 - kontrola po fazie / zaokrągleniu:** także dla brył ze ścianami z wieloma otworami sprawdzana jest cała bryła (wcześniej tylko zmienione ściany, co przepuszczało taki wynik); dodatkowo wynik nie może wyjść poza ramkę bryły sprzed operacji ani zostawić nowej ściany o zerowym polu. W razie błędu bryła zostaje bez zmian, z komunikatem.
- **Poprawka 2 - import:** gdy bryła z pliku ma pojedyncze wadliwe ściany, program usuwa je z domknięciem sąsiadów. Plik użytkownika po wczytaniu: bryła poprawna, 125 ścian, objętość 34 941,5 mm³ (zamiast niepoprawnej), ramka z = 0,25…17,25.
- **Ograniczenia (uczciwie):** dokładnej kolejności operacji użytkownika nie udało mi się odtworzyć na pliku c357c9d3 (tam faza 1 mm z obu stron płyty 2 mm jest odrzucana przez OpenCascade, a wartości tuż poniżej dają poprawną bryłę z bardzo cienką ścianką); naprawa przy imporcie usuwa wadliwą ścianę, więc w tym miejscu otwór ma przekrój bez cienkiej ścianki. Napraw działa tylko, gdy wynik jest poprawny i objętość/ramka są sensowne - inaczej bryła zostaje taka, jak w pliku.

# RCCAD Desktop 0.5.79 — Faza i zaokrąglenie otworów gruszkowych: cały kontur naraz

- **Objaw (plik c357c9d3):** otworów gruszkowych (dwa łuki o różnych promieniach) nie dało się sfazować, zaznaczając krawędzie po kolei: po zaznaczeniu kilku krawędzi pojawiał się błąd „Wynik nie jest poprawną bryłą B-Rep" albo „Ten promień / faza nie mieści się w geometrii".
- **Przyczyna:** kontur takiego otworu w modelu zawiera dwie mikro-krawędzie (proste po 0,01 mm) łączące łuki. OpenCascade potrafi sfazować taki kontur tylko w całości; częściowe zaznaczenie (np. same łuki bez łączników) daje wadliwy wynik. Zaznaczenie całego konturu naraz działało.
- **Poprawka:** gdy zaznaczona krawędź leży na konturze ściany płaskiej z mikro-krawędzią (krótszą niż 0,05 mm), zaznaczenie rozszerza się automatycznie na cały kontur - w podglądzie, w fazie, w zaokrągleniu i w zapasowej fazie klinem. Krawędzie dołączone automatycznie są pokazane tak samo jak krawędzie styczne. Zwykłe otwory i kontury bez mikro-krawędzi działają jak dotąd.
- **Sprawdzone:** zaznaczanie po kolei wszystkich sześciu krawędzi obu rodzajów otworów gruszkowych z pliku, faza i zaokrąglenie 0,3 mm i 1 mm - wszystkie kroki poprawne (wcześniej błąd po 4-5 krawędziach).
- **Eksport STEP:** model z pliku (także po fazie) zapisuje się do STEP bez błędu, po ponownym wczytaniu jest poprawną bryłą z tą samą objętością i bez uszkodzeń tolerancji. Jakiego błędu dostajesz po eksporcie, nie udało mi się odtworzyć - proszę o jego treść (zrzut ekranu albo komunikat programu, który otwiera STEP).
- **Ograniczenia (uczciwie):** mikro-krawędzie 0,01 mm zostają w modelu (to geometria z biblioteki); mogą przeszkadzać innym programom CAD przy wczytywaniu STEP.

# RCCAD Desktop 0.5.78 — Awaria sterty pamięci podczas wyciągania: siatki w tle liczone na kopii kształtu

- **Z activity.log i crash.log użytkownika:** wszystkie pięć awarii (kod 0xc0000374) wypadło w trybie wyciągania, kilkadziesiąt sekund po starcie wątku „Zadanie w tle (_warm_history)" (wstępne liczenie siatek całej historii, gdy nic nie robisz); ten wątek był obecny w każdym zrzucie.
- **Przyczyna (najbardziej prawdopodobna):** gdy procesy liczące nie odpowiadały albo było ich za mało, siatkowanie wracało do wątku w tle w programie głównym i zapisywało dane siatki w tych samych ścianach kształtu, których w tym samym czasie używało okno (podpowiedzi, wyciąganie, zapis). Równoległy zapis do tych samych ścian psuje stertę pamięci, a awaria wychodzi dopiero później.
- **Poprawka:** siatka liczona w wątku w tle powstaje na kopii kształtu (nie dotyka kształtu używanego przez okno), a wstępne liczenie historii w ogóle nie liczy siatek w programie głównym - tylko w procesach liczących (gdy są zajęte, próbuje później).
- **Ograniczenia (uczciwie):** to wniosek ze śladów, a nie odtworzona awaria - na Linuksie awarii nie da się wywołać. Jeśli po tej wersji awaria nadal wystąpi, wyślij kolejne crash.log i activity.log. Kopia kształtu to niewielki dodatkowy koszt czasu przy siatkach w tle.

# RCCAD Desktop 0.5.76 — Wyrównane ściany stają się jedną ścianą (naprawa mikro-stopni po połączeniu)

- **Objaw (plik e8678f5f):** po wyrównaniu dwóch powierzchni na jednej ściance i połączeniu brył ściany leżały na „prawie” tej samej wysokości (różnica 0,0002-0,0004 mm), więc model był jedną bryłą, ale ściany pozostawały osobne, rozdzielone ledwie widocznym stopniem - widoczne szwy zamiast jednej płaszczyzny. Zwykłe „czyszczenie” ich nie scalało, bo stopień zawierał wąską ściankę między nimi.
- **Poprawka:** po każdym połączeniu (dodawanie, wyciąganie z dodaniem, Operacja na bryłach - suma) program wykrywa płaskie ściany o tej samej normalnej, przesunięte o mniej niż 0,001 mm i stykające się, i ścina wystającą do poziomu sąsiedniej. Obie stają się jedną ścianą. W pliku zgłoszenia: 83 → 75 ścian, 0 mikroscian, bryła poprawna, jedna bryła, objętość zmienia się o 0,36 mm³ z 20629 (0,002%).
- **Zabezpieczenia:** poprawka jest odrzucana (zostaje wynik bez niej), gdy wynik byłby wadliwy, zmieniłby liczbę brył albo objętość o więcej niż 0,01%. Prawdziwe stopnie (od 0,001 mm w górę) nie są ruszane.
- **Wyciąganie i wycinanie na tym modelu:** 25 cykli wyciągnięcia (podgląd, zmiany wartości, zatwierdzenie, cofnięcie) oraz 80 losowych operacji suma/różnica na bryle z pliku - bez awarii, bez wadliwych wyników, żadna nie trwała dłużej niż 3 s. Awarii z Windows nie udało się odtworzyć na Linuksie (patrz 0.5.74).
- **Ograniczenia (uczciwie):** poprawka działa przy nowych połączeniach. Istniejący plik, w którym stopień już powstał, trzeba połączyć ponownie (cofnięcie i ponowne połączenie), bo nie ma osobnej komendy naprawy. Stopnie powstałe inaczej niż przez połączenie (np. samo wyciągnięcie do wysokości) nie są naprawiane.

# RCCAD Desktop 0.5.75 — Faza prostych krawędzi: koniec z „bardzo długą fazą”, która niszczyła projekt

- **Naprawa (plik z zamkami kluczowymi):** gdy zwykła faza OpenCascade nie udawała się na prostych krawędziach (np. faza 1 mm na prostych bokach zamka w płaszczyźnie z=2 mm), program używał zapasowej metody - klina - który wycinał rowek na całej długości obu sąsiednich ścian, a nie tylko wzdłuż krawędzi. W pliku zgłoszenia usuwał 84,4 mm³ zamiast ok. 7,7 mm³. Teraz klin biegnie tylko wzdłuż wskazanej krawędzi (7,67 mm³ w tym samym przypadku).
- **Kontrola wyniku:** faza klinem sprawdza, ile materiału faktycznie usunęła: gdy to więcej niż 1,5 raza oczekiwanej objętości (albo zmienia się liczba brył), operacja jest odrzucana z komunikatem „Faza … nie mieści się przy tych krawędziach”, a bryła zostaje bez zmian.
- **Zaokrąglenia:** sprawdzone na tych samych zamkach - wszystkie wyniki są poprawną bryłą albo są odrzucane z komunikatem (zaokrąglenia mają już kontrolę promienia, objętości i poprawności).
- **Ograniczenia (uczciwie):** zamki w płaszczyźnie z=0 w tym pliku mają krawędzie o długości 0 i drobne ściany (artefakt samego modelu z biblioteki). Zaokrąglenie ich okrągłych krawędzi oraz faza/zaokrąglenie wszystkich krawędzi naraz są tam odrzucane - program zostawia bryłę bez zmian i pokazuje komunikat zamiast psuć model. Faza lub zaokrąglenie samych prostych krawędzi tych zamków działa. Klin kończy się płasko na końcach krawędzi (nie prowadzi fazy dalej po łukach).

# RCCAD Desktop 0.5.74 — Tryb bezpieczny (bez wielowątkowości silnika geometrii) do wykrycia awarii pamięci

- **Kontekst:** crash.log użytkownika (0.5.72) pokazuje awarię sterty pamięci (0xc0000374) w wątku głównym; użytkownik zgłasza, że program zamyka się podczas operacji wyciągania. Na Linuksie 250 powtórzeń wyciągania z podglądem, zatwierdzaniem i cofaniem przeszło bez awarii, więc tej awarii nie udało się odtworzyć poza Windows.
- **Tryb bezpieczny:** gdy w folderze %LOCALAPPDATA%\RCCAD leży pusty plik safe.txt (albo ustawiona jest zmienna RCCAD_SAFE=1), silnik geometrii liczy na jednym wątku: operacje logiczne, siatkowanie i sprawdzanie ścian nie są równoległe (także w procesach liczących). Jest wolniejszy, ale pozwala sprawdzić, czy awarie pamięci pochodzą z równoległego liczenia. Bez pliku program działa jak dotąd.
- **Ograniczenia (uczciwie):** to narzędzie do zawężenia przyczyny, nie naprawa. Jeśli w trybie bezpiecznym awarie znikną, równoległość zostanie wyłączona na stałe tam, gdzie szkodzi; jeśli nie, activity.log i crash.log wskażą dalszy trop.

# RCCAD Desktop 0.5.73 — Diagnostyka awarii: ślad czynności, strażnik bez fałszywych alarmów

- **Z crash.log użytkownika (0.5.72):** o 11:10 nastąpiła awaria sterty pamięci (kod Windows 0xc0000374) w wątku głównym. Pozostałe wątki były bezczynne lub czekały (zapis w tle i przeliczanie historii nie liczyły w tym momencie), więc z samego śladu nie da się wskazać sprawcy - uszkodzenie sterty ujawnia się dopiero później niż powstaje.
- **Ślad czynności (activity.log):** program zapisuje w %LOCALAPPDATA%\RCCAD\activity.log, jakie zadania w tle i tryby pracy były uruchamiane (z godziną, czasem trwania i wątkiem). Po awarii razem z crash.log pokaże, co działo się tuż przed nią. Plik sam się obcina (po ok. 300 KB poprzedni trafia do activity.old).
- **Strażnik zawieszeń:** nie zgłasza już „braku reakcji” podczas uruchamiania programu (budowa okna trwa u użytkownika ponad 9 s, to nie zawieszenie); działa dopiero od chwili, gdy okno jest gotowe.
- **Ograniczenia (uczciwie):** to poprawka diagnostyczna - przyczyna awarii sterty nie jest jeszcze usunięta. Uruchamianie programu (budowa wszystkich paneli) nadal trwa kilka sekund.

# RCCAD Desktop 0.5.72 — Okno błędu „'NoneType' object has no attribute 'write'" po zamknięciu programu

- **Objaw:** po zamknięciu (albo awarii) programu pojawiały się okna „Unhandled exception in script” z błędem `'NoneType' object has no attribute 'write'` i `WinError 6`. To procesy liczące w tle: wersja okienkowa nie ma konsoli (stdout i stderr są puste), więc każdy komunikat procesu kończył się tym błędem i przesłaniał prawdziwy.
- **Poprawka:** puste stdout i stderr są podmieniane na wyjście puste już na starcie (także w procesach liczących), a proces liczący sam się zamyka, gdy program główny zniknie (sprawdzanie co 2 s).
- **Ograniczenia (uczciwie):** to usuwa okna błędów i zostawiające je procesy, ale nie jest przyczyną samej awarii programu głównego - ta, jeśli się powtórzy, zostanie opisana w crash.log (0.5.71).

# RCCAD Desktop 0.5.71 — Stabilność: zapis w tle bez zawieszania, dziennik awarii

- **Przyczyna zawieszeń i cichych zamknięć (najbardziej prawdopodobna):** zapis projektu w tle (autozapis i zapis po bezruchu) eksportował kształty razem z siatką trójkątów, czyli dokładnie tym, co okno w tym samym czasie buduje i zmienia. Zapis trzymał przy tym program zajęty (zmierzone w teście: okno stawało nawet na 2,5 s przy zapisie, po zmianie najwyżej 0,13 s), a równoczesny dostęp do tej samej siatki z dwóch wątków może zamknąć program bez komunikatu. Teraz zapis pomija siatkę (kształty zapisują się bez niej, szybciej i mniejszym plikiem; stare pliki otwierają się bez zmian, siatka i tak jest liczona przy otwarciu).
- **Dziennik awarii:** program zapisuje ślad awarii natywnej i błędów w wątkach do pliku crash.log (folder %LOCALAPPDATA%\RCCAD). Gdy okno nie reaguje dłużej niż 8 s, do tego pliku trafiają stosy wszystkich wątków (raz na minutę) - dzięki temu kolejne zawieszenie da się zdiagnozować.
- **Ograniczenia (uczciwie):** nie udało mi się odtworzyć samego zamknięcia programu w teście - poprawka usuwa wykrytą, realną przyczynę zawieszeń i najbardziej prawdopodobną przyczynę zamknięć. Jeśli zamknięcia będą się zdarzać nadal, plik crash.log wskaże przyczynę (prześlij go).

# RCCAD Desktop 0.5.70 — Szyk elementów: dokładne narzędzie wycięcia (naprawa błędnych wycięć w walcu)

- **Naprawa zgłoszona po 0.5.69:** wycięcie na obrzeżu walca (otwór kołowy ucinający brzeg) dawało w szyku kołowym złe wycięcia i niepoprawną bryłę. Przyczyna: wieko elementu zbudowane na powierzchni walca tworzyło narzędzie o złym kształcie (238 mm³ zamiast 357,5 mm³ w pliku zgłoszenia). Teraz narzędzie powstaje dokładnie: ściany elementu są usuwane z bryły, a narzędzie to różnica bryły przed i po (objętość zgodna z faktycznie usuniętą). Wieka na granicy służą już tylko jako zapas.
- **Oś walca:** oś i środek obrotu ustawiają się na osi walca także dla takich wycięć (wcześniej wyznaczanie osi zawodziło po cichu).
- **Sprawdzone:** plik z 0.5.69 - szyk 6 kopii daje dokładnie 5 nowych wycięć (usunięto 1787,6 mm³ = 5 x 357,5), jedna poprawna bryła; wcześniejsze bryły z pierwszego pliku (narożnik, krzywe i proste wycięcie) nadal działają.
- **Ograniczenia (uczciwie):** kopie, które po obrocie wychodzą poza bryłę, są pomijane lub program zgłasza brak zmiany; oś obrotu dla elementów niebędących na walcu ustawia się ręcznie.

# RCCAD Desktop 0.5.69 — Szyk elementów: narożniki, krzywe wycięcia i wycięcia w walcach

- **Naprawa zgłoszona po 0.5.68 (plik z 4 bryłami):** wycięty narożnik prostopadłościanu, krzywe (powierzchnia swobodna) i proste wycięcie w walcu nie były rozpoznawane, bo ich granica nie leży w jednej płaszczyźnie ani na walcu. Teraz, gdy wieka nie da się zbudować, bryła elementu powstaje przez usunięcie ścian elementu z bryły (sąsiednie ściany zasklepiają miejsce) i odjęcie wyniku od bryły. Dzięki temu rozpoznawane są także narożniki, krawędzie i wycięcia o zakrzywionym dnie.
- **Kopie jako wycięcia, nie bryły:** pole „Połącz z bryłą od razu” było zaznaczone, ale tryb wyniku zostawał na „Osobno” (zaznaczenie już zaznaczonego pola nie wysyłało sygnału), więc powstawały osobne bryły. Teraz po wskazaniu elementu wynik ustawia się na „Jedna bryła”.
- **Odporność łączenia:** gdy kopie zachodzą na siebie lub część wychodzi poza bryłę, kopie są odejmowane po jednej, a te, które psują bryłę, są pomijane (zamiast błędu całej operacji).
- **Ograniczenia (uczciwie):** pojedyncza płaska ściana bez wklęsłych krawędzi nie jest uznawana za element. Jeśli po obrocie kopie leżą w całości poza bryłą (np. oś obrotu daleko od niej), program zgłasza, że nie zmieniły bryły. Oś obrotu dla elementów innych niż na walcu należy ustawić samemu.

# RCCAD Desktop 0.5.68 — Wentylacja i Tekstury: szybsze otwieranie, bez zbędnego przeliczania, podświetlenie jednej ściany

- **Podświetlenie ściany:** przy wskazywaniu powierzchni w Wentylacji i Teksturach świeci się tylko ściana pod kursorem (pomarańczowa), a nie cała bryła. Zaznaczone ściany nadal świecą się trwale.
- **Nowa ikona Tekstur geometrycznych:** płyta w rzucie izometrycznym z wypukłymi piramidkami (dawna kratka rombów była zbyt podobna do Wentylacji).
- **Szybkie otwieranie okien:** miniatury wzorów rysują się po jednej w tle głównego wątku i są zapisywane na dysku (folder Ustawienia/thumbs), więc okno Wentylacji otwiera się od razu (zmierzone: z ok. 6,7 s do ok. 0,5 s; miniatury dochodzą po kolei, a od drugiego uruchomienia są gotowe).
- **Bez zbędnego przeliczania:** niezmieniona konfiguracja nie uruchamia podglądu od nowa (porównanie pełnej zawartości zadania i geometrii obiektów, także dla tablic i obrazów). Zastosuj korzysta z wyniku podglądu tego samego zadania: po podglądzie dokładnym zastosowanie jest natychmiastowe (zmierzone: tekstura ok. 7 s → 0,5 s), po podglądzie przestrzennym nie buduje się drugi raz planu i narzędzi elementów (zostaje sam Boolean). Zmiana poziomu podglądu nie liczy planu od nowa.
- **Przerywanie starych obliczeń:** nowe żądanie podglądu przerywa poprzednie, więc długie liczenie nieaktualnej konfiguracji nie blokuje kolejnych.
- **Ograniczenia (uczciwie):** pierwsze rysowanie miniatur (jednorazowe) nadal trwa kilka sekund, ale w tle. Gyroid 3D i podglądy graficzne nie korzystają z ponownego użycia wyniku. Samo wykonanie Boolean dla bardzo wielu elementów nie stało się szybsze - skrócono tylko powtarzanie pracy.

# RCCAD Desktop 0.5.67 — Szyk elementów: elementy na walcach i z zaokrągleniami

- **Naprawa zgłoszona po 0.5.66:** szyk kołowy elementów nie działał na walcach i na zaokrągleniach. Teraz element jest rozpoznawany także wtedy, gdy leży na powierzchni walcowej (otwór radialny w rurze, czop na wałku, kieszeń na walcu) - wieko elementu powstaje na powierzchni walca, a nie jako płaskie.
- **Zaokrąglenia:** promień u podstawy czopa, zaokrąglony czub i zaokrąglony brzeg kieszeni wchodzą do elementu i są powielane razem z nim.
- **Oś walca:** po wskazaniu elementu na walcu szyk kołowy sam ustawia oś obrotu i środek na osi tego walca (gdy jest równoległa do osi X, Y lub Z); komunikat informuje o tym.
- **Odległość od środka w szyku kołowym elementu** nie przesuwa już elementu (kopie zawsze powstają na bieżącym promieniu elementu).
- **Poprawki wewnętrzne:** rozpoznawanie elementu nie zmienia już geometrii wskazanej bryły (wieka budowane na kopiach krawędzi), a położenie punktów w wyniku Boolean (kompozyt) jest klasyfikowane po bryłach.
- **Ograniczenia (uczciwie):** oś walca ustawia się automatycznie tylko dla osi równoległych do X, Y lub Z (dla innych ustaw środek ręcznie); elementów na stożku, kuli i torusie nie testowałem osobno (środek obrotu trzeba tam wskazać samemu).

# RCCAD Desktop 0.5.66 — Wydajność widoku i kolejki teselacji

- Panel Obiekty aktualizuje zaznaczenie bez przebudowy listy.
- Widok pomija odświeżenie niezmienionej sceny i zachowuje bufory krawędzi przy zaznaczaniu całej bryły.
- Teselacja dopracowuje najpierw bryły w kadrze. Kolejka ma ograniczoną liczbę zadań, a cache siatek ma limit pamięci.
- Spóźniony wynik anulowanego podglądu nie uruchamia kolejnego zadania przed czasem.
- **Plik → Wydajność…** otwiera monitor z eksportem JSON.

W teście Qt aktualizacja zaznaczenia w panelu z 1000 widocznymi pozycjami zajęła 0,12 ms wobec 2129,7 ms w wersji 0.5.65. Pomiar dotyczy panelu, bez pomiaru FPS widoku 3D. Wydanie zawiera również cztery profile renderowania, pięć poziomów LOD i cele 30, 60 lub 120 FPS, import STEP z etapowym wyświetlaniem i ścieżkami złożeń oraz wspólne bufory OpenGL dla jednorodnych, sztywnych wystąpień. Wzorce o mieszanej topologii zachowują dotychczasowe grupowanie. Raport zawiera wyniki testu OpenGL i ograniczenia pomiarów.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

# RCCAD Desktop 0.5.65 — Szyk elementów bryły: otwory, wycięcia i wypukłości z opcją łączenia

- **Szyk → filtr „Element”.** Do puli wskazywanych obiektów doszły elementy bryły powstałe przy wyciąganiu i wycinaniu: otwory (przelotowe i nieprzelotowe), wycięcia, kieszenie oraz wypukłości (czopy, żebra). Wystarczy kliknąć ścianę elementu - program rozpoznaje cały element z geometrii B-Rep (obszar ścian połączonych krawędziami wklęsłymi albo wypukłymi, zamknięty płaskimi wiekami), podświetla go na pomarańczowo i podpisuje jako wycięcie / otwór albo wypukłość.
- **Wszystkie rodzaje szyku** (prostokątny, kołowy, wzdłuż linii) powielają sam element w bryle, z podglądem na żywo, uchwytami i jednym krokiem historii (Cofnij cofa całość, zapis projektu zachowuje element).
- **Nowa opcja „Połącz z bryłą od razu po zakończeniu operacji”** (domyślnie włączona): kopie wycięć są odejmowane od bryły, kopie wypukłości dodawane do niej - wynik to jedna bryła. Po odznaczeniu kopie zostają osobnymi obiektami w folderze na liście Obiekty.
- **Zabezpieczenia:** element rozpoznany tylko wtedy, gdy jego objętość jest wyraźnie mniejsza od bryły i zgodna z rodzajem (wypukłość leży w bryle, wycięcie poza nią); kopie leżące całkowicie poza bryłą dają czytelny komunikat zamiast pustej operacji; przy błędzie model zostaje bez zmian.
- **Ograniczenia (uczciwie):** element z zaokrągleniem u podstawy albo na obrzeżu, a także leżący na powierzchni walcowej (nieplanarna granica), nie jest rozpoznawany - program mówi o tym komunikatem. W szyku elementu pole odległości od środka obrotu jest zablokowane (element zostaje na swoim miejscu, kopie powstają wokół niego).

# RCCAD Desktop 0.5.64 — Tekstury geometryczne: 16 wzorów jako rzeczywista geometria na powierzchniach brył

- **Nowe narzędzie: Wzory → Tekstury geometryczne.** Radełkowanie krzyżowe, proste i spiralne, plaster miodu, punkty i półkule, piramidy, fale, Voronoi, blacha ryflowana, jodełka, pierścienie koncentryczne, łuski, plecionka, powierzchnia młotkowana, siatka trójkątna i własny wzór (szkic, plik SVG / DXF albo istniejąca bryła). Dodatkowo obraz PNG / JPG / BMP jako mapa wysokości (jedna powierzchnia B-Spline, nie bryła na piksel).
- **Powierzchnie:** płaska, walcowa, stożkowa, kulista, toroidalna, B-Spline i dowolna, także z otworami, cienkościenne, zaokrąglone, ze ściętymi krawędziami i z importu STEP. Wzór leży wzdłuż lokalnej normalnej. Na walcu liczba powtórzeń na obwodzie jest całkowita, bez podwójnych elementów na szwie. Kilka ścian: niezależny wzór, wspólny początek, kontynuacja przez krawędź, zachowanie kierunku, dopasowanie fazy (z informacją, gdy idealna ciągłość jest niemożliwa).
- **Tryby:** wypukły, wklęsły, mieszany, oddzielne bryły i podgląd graficzny (model bez zmian). Marginesy od krawędzi i otworów, trzy sposoby obsługi granicy (przycinanie, usuwanie niepełnych, dopasowanie bez przecinania), dopasowanie rozstawu, gradienty (liniowy, promieniowy, dwukierunkowy, od punktu, wzdłuż krzywej) wysokości, głębokości, wielkości, rozstawu, gęstości, kąta i grubości ścianki.
- **Trzy tryby dokładności:** Dokładny B-Rep, Zoptymalizowany B-Rep i Siatkowy (STL / 3MF). Wynik siatkowy jest szczelny (kontrola krawędzi) i wyraźnie oznaczony jako nie-B-Rep: bez STEP, bez zaokrągleń i fazowań. Przy zbyt wielu elementach (powyżej 6000 w trybie dokładnym i 10000 w zoptymalizowanym) albo gdy B-Rep zawiedzie na trudnej powierzchni, program przechodzi na siatkę i mówi o tym w raporcie. Największa obsługiwana liczba elementów to 20000 (powyżej - komunikat; 50000 kopuł wyczerpuje pamięć 8 GB). Eksport 3MF dodano do okna eksportu.
- **Zabezpieczenia:** ochrona minimalnej grubości ścianki (elementy pomijane i policzone, nie po cichu), kontrola wyniku (BRepCheck, objętość, niepołączone fragmenty), czytelne komunikaty, przy błędzie model zostaje bez zmian. Podgląd na żywo w trzech poziomach (obrysy, bryły elementów, wynik), w tle, z przerwaniem, z przewidywaną liczbą elementów i złożonością.
- **Biblioteka:** 12 gotowych konfiguracji i konfiguracje użytkownika (zapis, zmiana nazwy, duplikat, usuwanie, import i eksport JSON, zapis do pliku). Krok historii „Tekstury geometryczne”: edycja, wyłączanie, Cofnij / Ponów, zapis projektu; ściany odnajdywane po punkcie i normalnej.
- **Ograniczenia (uczciwie):** torus, powierzchnie B-Spline / wyciągnięte i wzory z nakładającymi się elementami (łuski, plecionka) liczą się wielokrotnie wolniej niż na płaszczyźnie (np. 160 kopuł na torusie ≈ 45 s), więc granica trybu B-Rep działa tam wcześniej. Fale i obraz powstają na jednej ścianie (przy kilku zaznaczonych na pierwszej). Relief (fale, obraz) jest ograniczony siatką do 100 × 100 punktów. Dokładność wyniku siatkowego zależy od tolerancji.


Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

### 0.5.63 — zaokrąglanie i fazowanie: diagnostyka, poprawki, wydajność; szyk kołowy „jak zegar”, TWIST

- **Zaokrąglenie / faza: zakres widoczny przed zatwierdzeniem.** OpenCascade przedłuża zaokrąglenie na krawędzie połączone stycznie. Przykład: jedna górna krawędź bryły z zaokrąglonymi narożnikami zaokrągla cały obwód. Te krawędzie są teraz pomarańczowe, a ich liczba jest w oknie. Zaznaczone krawędzie zostają niebieskie. Podgląd dużej bryły liczył się na wycinku, który obcinał taki łańcuch, więc podgląd różnił się od wyniku. Teraz wycinek obejmuje cały zakres.
- **Wynik liczy się raz.** Wcześniej operacja liczyła się podczas podglądu i drugi raz po Zastosuj. Teraz zaraz po podglądzie wynik całej bryły liczy się w tle, a Zastosuj / Enter go bierze. Szybkie zmiany wartości są łączone: dokładny podgląd rusza 180 ms po ostatniej zmianie.
- **Nieudana operacja:** model i historia zostają bez zmian, a narzędzie zostaje otwarte z tym samym zaznaczeniem. Krawędzie, na których OpenCascade się zatrzymał, są czerwone. Promień nie jest zmniejszany samoczynnie.
- **Kontrola wyniku:** BRepCheck, liczba brył, brak szczelin, zmiana objętości, promień powierzchni zaokrąglenia równy zadanemu.
- **Ochrona przed zawieszeniem:** OpenCascade potrafi się zapętlić przy fazowaniu niektórych zestawów krawędzi. Obliczenia w procesie liczącym mają limit czasu. Po jego przekroczeniu albo po awarii procesu jest komunikat, program działa dalej, a operacja nie liczy się ponownie w oknie.
- **Identyfikacja krawędzi** odbywa się po tożsamości topologicznej (także stożki i kule z krawędziami zdegenerowanymi). Gdy bryła zmieni się przy otwartym narzędziu, jej zaznaczenie jest usuwane, zamiast trafić w inne krawędzie.
- **Bryły z setkami / tysiącami otworów** (płyty, perforacje, Wentylacja):
  - siatka ściany z wieloma otworami liczy się algorytmem Delabella i kawałkami. Wcześniej przy ok. 1500 otworach w ścianie program kończył się brakiem pamięci;
  - kontrola poprawności takich ścian nie sprawdza przecięć każdego otworu z każdym (kwadratowy czas).
  - Pomiary dla płyty z 10 042 krawędziami: zaokrąglenie krawędzi 87,4 s → 5,9 s, siatka: awaria → 11,2 s. Dla 5024 krawędzi: 22,6 s → 2,7 s, siatka: awaria → 5,0 s.
- **Szyk kołowy → „Odwróć kopie do pionu (jak cyfry zegara)”**: kopie przesuwają się po okręgu bez obracania i zachowują orientację oryginału. Działa dla szkiców i brył, zapisuje się w historii.
- **TWIST:** skręcona kopia jest widoczna od razu po wskazaniu bryły. Wcześniej ruch myszy nad modelem zastępował podgląd podświetleniem, więc bryła znikała do pierwszego ruchu pierścienia.

### 0.5.62 — Generator obudów etapy 20-22 i nowe narzędzie Wentylacja

- **Prowadzenie przewodów** (Obudowy → Prowadzenie przewodów, etap 20): przewody okrągłe, wielożyłowe, wiązki, płaskie, taśmowe, w osłonie i rurki. Początek i koniec są na złączach komponentów. Można dodać punkty pośrednie. Tryby: najkrótsza, przy ściankach, przy dnie, ortogonalna, przestrzenna, przez punkty, ręczna. Trasę liczy A* na siatce wnętrza; w trybie ortogonalnym załamania mają odstęp pod promień gięcia, a łuki i B-spline mają kontrolę promienia. Przewód płaski leży w jednej płaszczyźnie, bez skręcania. Bryła przewodu jest B-Rep i ma kontrolę kolizji. Uchwyty (klipsy, opaski, kanały, prowadnice narożne, odciążenia) są połączone z obudową. Po przesunięciu komponentu przewody przeliczają się.
- **Optymalizacja obudowy** (etap 21). Tryb A zmienia tylko orientację obudowy. Tryb B zmienia też rozmieszczenie i obroty komponentów, ale tylko jako propozycję. Cele mają wagi: objętość, materiał, masa, wymiary, długość przewodów. Ograniczenia: blokady, dno, złącza przy ściance, strefy serwisowe i zabronione. Szybki etap na ramkach poprzedza dokładną kontrolę wariantów na B-Rep. Lista wariantów pokazuje porównanie i podgląd. Zastosuj to jeden krok historii. Program nie gwarantuje optimum globalnego.
- **Dopasowanie przestrzenne 3D** (etap 22):
  - analiza i strefa ochronna komponentów (odsunięcie B-Rep albo OBB / AABB), odległości i rozłączne obszary;
  - otoczka wypukła 3D (QuickHull, płaszczyzny podparcia, dualność biegunowa, dokładna kontrola zawierania);
  - obudowa z przekrojów (otoczki 2D w stacjach, powierzchnie prostokreślne, kontrola analityczna, osobne obudowy dla rozłącznych obszarów);
  - kształt organiczny (powierzchnia B-spline z wygładzaniem);
  - ścianki stałe albo z lokalną grubością dna i pokrywy;
  - podział na korpus i pokrywę z zakładką lub wpustem;
  - walidacja odstępów, minimalnej grubości i wyjmowania pokrywy.
- **Nowe narzędzie Wzory → Wentylacja**: uniwersalny generator otworów i perforacji na dowolnych bryłach i powierzchniach (płaskie, walec, stożek, kula, torus, B-spline, obudowy, import STEP).
  - Biblioteka 47 wzorów i 10 wzorów maskownic wentylatorów (25-200 mm, rozstaw otworów montażowych z tabeli) z miniaturami, wyszukiwaniem, ulubionymi i szablonami użytkownika (import / eksport).
  - 17 układów i tryby wypełniania A-F. Tryb krawędzi do wyboru. Gradienty 10 parametrów (8 kierunków, 7 funkcji). Do tego wzory mieszane, Voronoi, Gyroid 2D i Gyroid 3D (wycięcie albo osobna bryła), własny wzór ze szkicu oraz import SVG / DXF z kontrolą konturów.
  - Rodzaje otworów: przelotowy, ślepy, zagłębienie, stożkowy, stopniowany, ukośny, o zmiennym przekroju, fazowany, zaokrąglony, kanał, żaluzje. Kierunki cięcia: normalna, oś, wektor, kąt, promieniowo. Tryby głębokości do wyboru.
  - Wiele ścian: niezależnie, wspólny rzut, kontynuacja przez krawędzie i zaokrąglenia, zawijanie. Odwzorowania na powierzchniach zakrzywionych do wyboru.
  - Strefy zabronione (prostokąt, okrąg, wielokąt, komponent, szkic). Margines od istniejących otworów. Program wykrywa żebra i słupki za ścianką. Pojedyncze otwory można edytować: przesunąć, zmienić, usunąć, zablokować, dodać.
  - Statystyki powierzchni otwartej i usuniętej masy. Trzy poziomy podglądu z uchwytami. Krok historii z regeneracją, Cofnij / Ponów, Esc / Enter.
  - Tysiące otworów cięte są kawałkami. Wyniki pomiarów na płycie 400 × 300: 1000 otworów ok. 9 s, 5000 ok. 43 s, 10 000 ok. 89 s.
- **Połącz szkice**: szkic połączony z kilku zamkniętych kształtów działa teraz w Wyciągnięciu i Wycięciu, także w innej bryle. Wcześniej wskazanie go powodowało błąd. Każdy kształt jest osobnym profilem, a kształt leżący wewnątrz innego jest otworem.
- **Przeciągnięcie wzdłuż ścieżki**: ścieżką może być linia narysowana narzędziem Szkic na walcu albo Szkic na narożniku. Ścieżka biegnie po powierzchni bryły tak, jak ją widać: na walcu i zaokrągleniu jako krzywa na powierzchni, na ostrym narożniku łamie się na krawędzi.

### 0.5.61 — Generator obudów, etap 19: panel sterowania

- **Panel sterowania** (Obudowy → Panel sterowania): ramki wyświetlaczy LCD / OLED i ekranów dotykowych (powierzchnia aktywna osobno od modułu, ramka z każdej strony, montaż na równi / poniżej / powyżej, podpory, miejsce na złącze), zagłębienia, otwory pod enkodery i potencjometry, pokrętła (5 kształtów, wałki okrągłe / D / sześciokątne / wielowypustowe / z profilu), przyciski mechaniczne (nasadka, trzpień, ogranicznik, prowadnica, kontrola spoczynku i naciśnięcia), przyciski membranowe, suwaki, przełączniki, prowadnice światła (proste, stopniowane, zakrzywione), maskownice głośników, otwory mikrofonowe, okna ochronne; rozmieszczanie (wyrównanie, środek, symetria, rozstaw, szyk). Elementy ruchome i okna to osobne bryły.

### 0.5.60 — Generator obudów, etapy 17-18: mocowania zewnętrzne i przegrody wewnętrzne

- **Mocowania zewnętrzne** (Obudowy → Mocowania zewnętrzne): uchwyt ścienny, kołnierz, ucho, otwory kluczowe i podłużne, uchwyt narożny, zaczep DIN TH35-7,5 / TH35-15 (IEC/EN 60715: 35 / 27 / 1 mm), VESA MIS-D 75 / 100 (M4), nóżki, gniazda gumowych nóżek, klips do paska, uchwyt opaski, obejma rury, według szkicu; rozmieszczenie pojedyncze / symetryczne / narożne / szyki / ręczne / wskazane punkty, przesuwanie i obrót strzałkami; integralne, osobne albo odłączane z otworami; kontrole kolizji, dostępu narzędzia, otworów ślepych.
- **Przegrody wewnętrzne** (Obudowy → Przegrody wewnętrzne): pełne, częściowe, perforowane, wyjmowane / wsuwane (prowadnice, kontrola wyjmowania na całej drodze), poziome, pionowe, ukośne, zakrzywione, półki, kanały kablowe i powietrza, według szkicu; przepusty; komory (liczba, wymiary, udziały, propozycja według komponentów) i przypisanie komponentów do komór. Przegroda nie jest certyfikowaną izolacją.

### 0.5.59 — Generator obudów, etap 16: żebra wzmacniające

- **Nowe narzędzie Obudowy → Żebra wzmacniające**: powierzchnie wewnętrzne / zewnętrzne, płaskie / zakrzywione (Shift - kilka), rodzaje: pojedyncze, równoległe, krzyżowe, siatka prostokątna i trójkątna, plaster miodu, promieniowe, narożne, wzmocnienia słupków, według szkicu.
- Parametry: grubość, wysokość stała / narastająca / ze ściętymi końcami, długość, rozstaw, liczba, kąt, pochylenie boków, zaokrąglenie podstawy, margines, odstęp od komponentów, minimalna długość fragmentu; strzałki wysokości i rozstawu z uproszczonym podglądem.
- Dopasowanie do powierzchni (także zakrzywionych) i przeszkód: komponenty (obniżanie / skracanie / dzielenie), pokrywa, otwory słupków, otwory i wentylacja w powierzchni; usuwanie krótkich i niepołączonych fragmentów, usuwanie wybranych żeber z listy.
- Żebra połączone objętościowo z częścią (jedna bryła B-Rep), krok historii z edycją, cofaniem i regeneracją obudowy. Bez deklaracji wytrzymałości.

### 0.5.58 — Generator obudów: usunięte ograniczenia etapów 3-15

- **Zamknięcia dla wszystkich kształtów** (cylinder, elipsa, wielokąt, trapez, pulpit, kontur, zaokrąglenia w innej osi) i dla podziału płaszczyzną bazową / ścianą elementu (prostopadłego do osi obudowy): elementy na rzeczywistym obrysie przekroju, przycinane do obrysu zewnętrznego, kontrola krzywizny i pochylenia ścianek; pokrywa wsuwana / jaskółczy ogon - nadal tylko proste równoległe ścianki.
- **Ciągła kontrola ruchu** (otwieranie, wysuwanie, zawiasy, wkładanie elementów) zamiast 10 próbek: odcinki bez możliwości kolizji pomijane z gwarancją, przy zbliżeniu ścian sprawdzenie co 0,5 mm / 1 mm lub 1°.
- **Kontur o zmiennym przekroju** (warstwy przekroju).
- **Dokładny luz kierunkowy** w trybie rzutu konturu (suma Minkowskiego).
- **Rowek DIN i uszy montażowe** dla wszystkich kształtów (rowek - przy płaskim dnie).
- **Wydajność**: wentylacja z wieloma otworami ok. 3,7× szybciej, obudowy eliptyczne z połączeniem ok. 2-3× szybciej.
- **Masa z wypełnieniem druku** (wypełnienie %, grubość obrysów).
- **Poprawione błędy**: słupki śrub / magnesów przenikały się z zakładką pokrywy; dwa zawiasy mogły na siebie nachodzić; pokrywa na jaskółczy ogon nie dawała się wysunąć (wypust czołowy).

### 0.5.57 — Generator obudów, etap 15: szablony, eksport, zestawienie

- **Biblioteka 12 konfiguracji** (Utwórz obudowę → Szablon): uniwersalna, PCB, wyświetlacza, sterownika, zasilacza, czujnika, pilota, pulpitowa, na szynę DIN, wentylowana, z uszczelką, ścienna - parametry i reguły, dopasowywane do elementów; wentylacja z szablonu jako osobne kroki historii.
- **Szablony użytkownika**: „Zapisz jako szablon…” (folder Ustawienia/Szablony obudów), bez elementów i geometrii.
- **Sposób montażu**: rowek pod szynę DIN TS35 w dnie, uszy z otworami do montażu na ścianie.
- **Zestawienie** (Kontrola obudowy → krok 3): objętość, powierzchnia, wymiary zewnętrzne i szacunkowa masa z gęstości materiału.
- **Eksport do folderu**: STEP (części i całość), STL, 3MF, DXF (rozwinięcia blach z liniami gięcia, płyty laserowe), SVG (kontury), zestawienie CSV i TXT; bryły sprawdzane BRepCheck przed zapisem.

### 0.5.56 — Generator obudów, etapy 8-14

- **Etap 8 - Otwór na element** (Obudowy → Otwór na element): element (bryła / ściany), proponowana najbliższa ścianka obudowy (do zmiany), kierunek wycięcia; tryby: dokładny rzut konturu, obrys prostokątny, okrągły, prostokąt zaokrąglony, biblioteka (USB-A, USB-C, Micro USB, HDMI, RJ45, DC, SD, microSD, przyciski, przełączniki, wyświetlacze - wymiary do zmiany), własny szkic; luzy w czterech kierunkach, przesunięcie, obrót; otwór przelotowy, zagłębienie, podfrezowanie, wycięcie stopniowane; miejsce na wtyczkę, przewód i dostęp palca; wycinane tylko narzędzie, kontrola uszkodzeń mocowań / zamknięć / sąsiednich ścianek; każdy otwór - osobny krok.
- **Etap 9 - systemy zamykania**: śruby (słupki, otwory, pogłębienia, nakrętki / inserty), zatrzaski elastyczne (ramiona, haki, najazdy, gniazda), pokrywa wsuwana i jaskółczy ogon (prowadnice, ogranicznik, luzy), zawiasy (współosiowe kostki, otwór na sworzeń), magnesy, połączenia wciskane, rowek uszczelki; rozmieszczenie automatyczne z ręczną korektą, kilka systemów naraz, kontrola kolizji i otwierania (próbkowana).
- **Etap 10 - Wentylacja** (Obudowy → Wentylacja): 9 wzorów (okrągłe, kwadratowe, prostokątne, sześciokątne, szczeliny, szczeliny zaokrąglone, promieniowy, żaluzje, kratka pod wentylator 25-140 mm z edytowalnym rozstawem), wypełnianie obszaru, powierzchnia otwarta i jej udział, cięcie zbiorcze tylko w docelowej części, kontrola kolizji, uproszczony podgląd i dokładna geometria po zmianie.
- **Etap 11 - obudowa dopasowana do konturu**: obrys wypukły, wklęsły (stopień dopasowania), dokładna suma rzutów, wygładzony, własny szkic; przewężenia, dokładność, uproszczenie, fragmenty, łączenie obszarów; odsunięcia BRepOffsetAPI_MakeOffset, kontrola samoprzecięć, podpowiedź obrysu wypukłego (tryb nie zmienia się sam).
- **Etap 12 - Kontrola obudowy**: kolizje (objętościowe vs styk), odstępy, grubości, poprawność B-Rep, fragmenty, powłoki, samoprzecięcia, montaż i otwieranie (próbkowane); wyniki Poprawne / Ostrzeżenie / Błąd z podświetleniem; w oknie tworzenia i jako osobne narzędzie.
- **Etap 13 - obudowa parametryczna**: dwuklik = edycja z zachowanymi parametrami, tryby: automatyczna / ręczna aktualizacja, zamrożenie, konwersja do brył; przeniesienie referencji po zmianie elementów, ostatnia poprawna geometria przy błędzie, operacje składowe do edycji.
- **Etap 14 - technologia produkcji**: 14A druk 3D (nawisy, cienkie ścianki, przestrzeń robocza, podział z kołkami), 14B blacha (moduł blach RCCAD, rozwinięcia, linie gięcia, BA, K), 14C frezowanie CNC (promienie, dogbone, dostępność), 14D cięcie laserowe (płyty z noskami i wpustami, kerf, luz, otwory, rozkrój).

### 0.5.55 — Generator obudów, etapy 6 i 7: otwory montażowe i mocowania

- **Etap 6 - punkty montażowe** (Obudowy → Utwórz obudowę → Punkty montażowe):
  - „Wykryj otwory montażowe”: analiza topologii B-Rep (TopExp_Explorer, BRepAdaptor_Surface) - powierzchnie cylindryczne i stożkowe grupowane po wspólnej osi; otwór tylko przy wklęsłych ścianach o pełnym obwodzie z otwartym końcem (wałki, łuki i zaokrąglenia pomijane);
  - rozpoznawane otwory zwykłe (przelotowe), ślepe, pogłębione (walcowo / stożkowo) i stopniowane: średnica, środek wejścia, kierunek osi, głębokość, przelotowość, strona obudowy, dostępność od strony obudowy;
  - filtry: zakres średnic, kierunek osi, rodzaje; znaczniki 3D (do decyzji / zatwierdzony / odrzucony / wybrany), klik w znacznik wybiera otwór;
  - Zatwierdź, Odrzuć, Zmień kierunek, Wskaż walec (ręcznie), Dodaj punkt (ręcznie); zatwierdzone punkty zapisane z parametrami w definicji obudowy.
- **Etap 7 - mocowania** w zatwierdzonych punktach:
  - słupki cylindryczne, prostokątne, stożkowe, z żebrami (kliny BRepPrimAPI_MakeWedge), kołki zatrzaskowe, prowadnice wsuwane, podpory bez otworu;
  - otwór pod wkręt, przelotowy pod śrubę, gniazdo nakrętki (od zewnątrz ścianki), gniazdo insertu termicznego, otwór pod gwint z opcjonalnym gwintem kosmetycznym RCCAD (bez geometrii zwojów); rozmiary M2-M5;
  - parametry: średnica, średnica górna, szerokość, wysokość, głębokość otworu, grubość i liczba żeber, luz, rowek i długość prowadnicy;
  - wysokość automatyczna (od powierzchni montażowej elementu do wewnętrznej powierzchni dna / pokrywy / ściany w kierunku mocowania) z ręcznym nadpisaniem; mocowania od dna, pokrywy i ścian bocznych;
  - wspólna edycja wszystkich mocowań i indywidualna edycja wybranego punktu;
  - słupek wchodzi w ściankę i po BRepAlgoAPI_Fuse tworzy z częścią obudowy jedną poprawną bryłę; kolizje z elementami blokują Zastosuj.

### 0.5.54 — Generator obudów, etap 5: kształty obudowy

- **Obudowy → Utwórz obudowę → Kształt obudowy**: prostokątna, z zaokrąglonymi narożnikami, ze sfazowanymi narożnikami, cylindryczna, eliptyczna, wielokątna, trapezowa, pulpitowa (pochylona góra).
  - parametry: promień narożników, wielkość fazowania, średnica, średnice X / Y, liczba boków, kąt pochylenia, wysokość przedniej i tylnej ścianki, orientacja kształtu (oś Z / X / Y, kierunek pochylenia, strona przodu);
  - „Dopasuj automatycznie do elementów”: wymiary wyznaczane z rzeczywistej geometrii elementów (punkty siatek w okręgu / elipsie / wielokącie / narożnikach / pochyleniach) i sprawdzane operacją Boolean - nie z samej ramki; ręczne wymiary są sprawdzane (za małe - komunikat z najmniejszą wartością);
  - profile 2D tworzone przed wyciągnięciem (zaokrąglenia narożników na profilu - BRepFilletAPI_MakeFillet2d), walce - BRepPrimAPI_MakeCylinder, wyciągnięcia - BRepPrimAPI_MakePrism, wnętrze - Boolean Cut;
  - grubości ścianek zachowane, podział na podstawę i pokrywę (etap 4) działa dla każdego kształtu; walidacja geometrii po każdej zmianie kształtu.

### 0.5.53 — Generator obudów, etapy 3 i 4: manipulatory, podgląd, podstawa i pokrywa

- **Etap 3 - interaktywny podgląd obudowy** (Obudowy → Utwórz obudowę):
  - sześć strzałek na ścianach obudowy (X−, X+, Y−, Y+, Z−, Z+) - przeciąganie zmienia tylko tę stronę, pozostałe ściany stoją;
  - przełącznik strzałek: odstępy od elementów / wymiary zewnętrzne / grubości ścianek; „Symetrycznie” zmienia też przeciwną stronę;
  - wartości przy strzałkach (purpurowe ramki) - klik otwiera pole do wpisania liczby; pola w okienku idą za strzałką na żywo, a zmiana pola przestawia strzałki;
  - przezroczystość podglądu, „Pokaż elementy w środku”, podświetlenie ściany pod strzałką, „Przekrój podglądu” (oś X / Y / Z, położenie od środka) - wszystko tylko w podglądzie;
  - przy przeciąganiu uproszczony podgląd bez liczenia bryły; po puszczeniu (i chwilę po zmianie pola) dokładna bryła B-Rep liczona w tle; wynik starszego przeliczenia nigdy nie zastępuje nowszego.
- **Etap 4 - podział na podstawę i pokrywę:**
  - kierunek: wzdłuż osi X / Y / Z obudowy, według płaszczyzny XY / XZ / YZ albo według klikniętej płaskiej ściany elementu;
  - położenie w mm albo w % wymiaru obudowy (przełączenie jednostki nie przesuwa płaszczyzny); zielona strzałka przesuwa płaszczyznę podziału;
  - połączenia: płaskie powierzchnie styku, zakładka wewnętrzna, zakładka zewnętrzna, pióro i wpust - szerokość, wysokość, głębokość i luz montażowy;
  - podział BRepAlgoAPI_Splitter, połączenie operacjami Boolean; obie części sprawdzane (jedna poprawna bryła każda, BRepCheck_Analyzer); kontrola, czy połączenie mieści się w ściankach i nie wchodzi w elementy w środku;
  - widok złożony / rozstrzelony z regulowaną odległością - tylko w podglądzie, położenie brył w projekcie bez zmian;
  - Zastosuj / Enter: dwie osobne bryły „Obudowa N - podstawa” i „Obudowa N - pokrywa” w grupie „Obudowa N” (krok „Obudowa z pokrywą”, Cofnij / Ponów, zapis projektu); elementy źródłowe bez zmian.
- Obudowy z generatora są na liście Obiekty w pozycji „Obudowy”.

### 0.5.52 — Generator obudów, etap 2: prostokątna obudowa

- **Obudowy → Utwórz obudowę** tworzy teraz prostokątną obudowę jako bryłę B-Rep: zewnętrzny prostopadłościan (BRepPrimAPI_MakeBox) minus wnętrze (BRepAlgoAPI_Cut), sprawdzona BRepCheck_Analyzer.
  - odstępy od elementów X−, X+, Y−, Y+, Z−, Z+ i grubości czterech ścianek bocznych, dna i góry; „Jednakowe” wiąże wszystkie odstępy (albo wszystkie grubości) jednym parametrem;
  - trzy rodzaje: otwarta (bez górnej ścianki), całkowicie zamknięta (pusta w środku), pełna bryła zewnętrzna;
  - wymiary wewnętrzne (przestrzeń elementów + odstępy) i zewnętrzne (+ grubości ścianek) w okienku, zewnętrzne także na widoku;
  - złe wartości zablokowane (odstęp ≥ 0, ścianka ≥ 0,2 mm; Zastosuj wyłączone, gdy obudowa nie może powstać);
  - podgląd liczony w tle, półprzezroczysty - nic nie trafia do projektu; Zastosuj / Enter dodaje nową bryłę „Obudowa N” (krok „Obudowa prostokątna”, Cofnij / Ponów, zapis), elementy źródłowe bez zmian i nieodejmowane od obudowy;
  - przeliczenie historii buduje obudowę z aktualnego położenia elementów; projekty z etapu 1 (definicja obudowy) wczytują się jak dotąd.

### 0.5.51 — Generator obudów, etap 1: elementy, układ, przestrzeń

- **Nowa zakładka Obudowy → Utwórz obudowę.**
  - elementy: bryły zaznaczone przed uruchomieniem od razu na liście; klik w widoku albo na liście Obiekty dodaje / usuwa (cała grupa razem); „Usuń z listy”, „Wyczyść”; obsługa brył z RCCAD i z importu STEP (oznaczone „STEP”); elementy podświetlone na niebiesko;
  - układ współrzędnych: Globalny (wspólna ramka Bnd_Box), Lokalny (zorientowana ramka Bnd_OBB, oś Z najbliżej pionu) albo Ze ściany (wskazana płaska ściana: Z - jej normalna, X - najdłuższa krawędź); rzeczywiste położenie i obrót każdej bryły uwzględnione;
  - wymiary X, Y, Z w okienku i na widoku (linie wymiarowe przestrzeni), tymczasowy podgląd przestrzeni - nic nie trafia do projektu do czasu Zastosuj;
  - Zastosuj / Enter zapisuje definicję obudowy (obiekt „Obudowa”, lista Obiekty → Obudowy, krok historii „Definicja obudowy”; Cofnij / Ponów, zapis projektu). Elementy źródłowe nie są zmieniane; przy przeliczaniu historii przestrzeń liczy się z aktualnego położenia elementów. Esc / Anuluj - bez zmian.
- Ścianki obudowy, odstępy, podział, mocowania, otwory i zamknięcia - kolejne etapy (struktura danych definicji ma na nie miejsce).

### 0.5.50 — Wymiar do punktu na siatce

- **Wymiar - punkt w dowolnym miejscu**: oprócz punktów kształtów (końce, środki) można kliknąć dowolne miejsce szkicu. Kursor przyciąga się tak jak przy rysowaniu zwykłej linii: do narożników kratki siatki, krawędzi i punktów szkicu, a od pierwszego punktu linia prostuje się poziomo, pionowo albo pod 45° (wtedy robi się czerwona). Od pierwszego punktu do kursora widać linię wymiaru.
  - stały punkt (np. siatka) nie przesuwa się - wpisany wymiar przesuwa kształt z drugiego końca;
  - dwa stałe punkty dają samą linię wymiaru (pomiar), nic się nie przesuwa;
  - pojedyncza linia kliknięta poza punktami - jak dotąd wymiar jej długości.

### 0.5.49 — Edycja i usuwanie zaokrągleń i faz, ukryte obiekty bez wpływu, rysunek ze szkiców, fasolka od środka

- **Zaokrąglij / Fazuj - istniejące zaokrąglenia i fazy**: po najechaniu kursorem podświetlają się na pomarańczowo (także w bryłach z importu STEP, bez historii).
  - kliknięcie zaznacza je jak krawędź - pojawia się strzałka; przeciąganie (albo wpisanie wartości) powiększa lub pomniejsza zaokrąglenie / fazę z podglądem na żywo, Zastosuj / Enter zapisuje; przełącznik Zaokrąglij / Fazuj zamienia rodzaj;
  - Delete usuwa zaokrąglenie / fazę - zostaje ostry narożnik, jakby jej nie było;
  - kroki historii „Zmiana zaokrąglenia / fazy” i „Usunięcie zaokrąglenia / fazy” (Cofnij działa); narzędzie zostaje otwarte, Esc odznacza.
- Gładki brzeg zaokrąglenia nie podświetla się już jako krawędź do zaokrąglenia - kliknięcie w jego okolicy wybiera samo zaokrąglenie.
- Zaokrąglenie zrobione krokiem historii: zmiana rozmiaru poprawia ten krok (bez duplikatu); zaokrąglenie / faza z importu dostaje nowy krok, a narzędzie zostaje otwarte.
- **Poprawka: ukryte obiekty nie przeszkadzają.** Obiekty ukryte okiem na liście Obiekty nie podświetlają się pod kursorem, nie dzielą obszarów szkiców (ukryty walec albo okrąg pod prostokątem dzielił go i nie dało się wyciągnąć całego prostokąta), nie robią otworów w ścianach i nie przyciągają. Krok wyciągnięcia zapamiętuje ukryte obiekty - przeliczenie historii daje ten sam wynik.
- **Fasolka od środka** (pasek boczny szkicu, strzałka przy fasolce - jak przy okręgu i prostokącie): klikasz środek, potem koniec osi - drugi koniec rysuje się na żywo jako odbicie po drugiej stronie środka - a na końcu szerokość. Gotowa fasolka ma zwykłe wymiary (długość, szerokość).
- **Rysunek techniczny ze szkiców**: Rysunek i Rysunek automatyczny przyjmują też szkice (podświetlenie, klik, Shift + klik, lista Obiekty) - płaski rzut w płaszczyźnie szkicu z wymiarami i okręgami.

### 0.5.48 — Anuluj liczenie, przyciąganie do prostych linii, środki szkiców w Wymiarze

- **„Anuluj liczenie” pod kostką nawigacji**: przycisk widoczny tylko razem z paskiem postępu. Przerywa operację, podglądy i przygotowania w tle - procesy liczące są zamykane (także zawieszone na jednej operacji) i startują od nowa - zamyka bieżące narzędzie i zostawia projekt taki, jak przed liczoną zmianą. Spóźniony wynik przerwanej operacji jest pomijany.
- **Przesuń myszą - przyciąganie do prostych linii**: wierzchołek albo środek przesuwanego szkicu (i bryły) klei się do prostej linii innego szkicu, a wierzchołek innego szkicu do przesuwanej linii (znacznik „na linii”) - obok wcześniejszych: środek, wierzchołek, proste w jednej linii, styczność. To samo przyciąganie działa przy przeciąganiu kształtu w narzędziu Wymiar.
- **Wymiar - punkty w środkach wszystkich szkiców**: oprócz środków okręgów, końców i środków linii można wskazać środek każdego kształtu - prostokąta, wielokąta, połączonego szkicu (środek ciężkości obrysu), a łamanej otwartej środek jej ramki.

### 0.5.47 — Wymiar: edycja, przesuwanie myszą, kilka wymiarów z punktu; odznaczanie prawym przyciskiem

- **Poprawiona edycja wymiaru**: wpisanie nowej wartości po kliknięciu wymiaru i Enter w otwartym szkicu nie zmieniało odległości (Enter przejmowało narzędzie) - teraz zmienia.
- **Wymiar - tylko wybór punktów i przesuwanie**: lewy przycisk nie obraca już widoku i nie otwiera zmiany rozmiaru kształtów. Przeciągnięcie kształtu przesuwa go w płaszczyźnie szkicu, linie wymiarów idą za nim, a wartości zmieniają się na bieżąco (z przyciąganiem do środków, linii i stycznych; Alt - bez). Widok przesuwasz prawym przyciskiem albo kółkiem.
- **Kilka wymiarów z jednego punktu** (np. od środka jednego okręgu do kilku innych) - każdy da się potem edytować osobno.
- **Odznaczanie prawym przyciskiem** w Lustrze, Połącz szkice, Wymiarze, Dopasowaniu i Wyrównaniu: prawy klik na wybranym szkicu, ścianie, linii albo punkcie odznacza go.
- **Dopasowanie i Wyrównanie nie zamykają się po Zastosuj** - od razu można wybrać kolejne szkice i cel (wcześniej po ponownym otwarciu stare zaznaczenie blokowało wybór nowych). Okno zamyka Zamknij albo wybór innego narzędzia.

### 0.5.46 — Dopasowanie i Wyrównanie szkiców, szybsze Zastosuj przy wyciąganiu

- **Dopasowanie szkicu** (górny pasek, zakładka Szkic): zaznaczony szkic (albo kilka) przenosi się na środek wskazanej płaskiej ściany bryły albo zamkniętego szkicu i kładzie na ścianie (także pionowej / skośnej - płaszczyzna szkicu obraca się razem z nim). Obrót wokół środka co 90° albo o wpisany kąt, podgląd na żywo, wymiary szkicu zostają.
- **Wyrównanie szkicu**: wskazana prosta linia szkicu albo skrajny punkt okręgu / łuku ustawia się na linii wzorcowej - prostej krawędzi bryły w płaszczyźnie szkicu albo linii innego szkicu. Skośna linia najpierw obraca się równolegle do wzorca; szkic przesuwa się prostopadle do wzorca.
- **Wyciąganie i wycinanie - sprawdzone**: podgląd pokazywał tylko bryłę-narzędzie, a dokładny wynik (bryła + połączenie / wycięcie) liczył się dopiero po Zastosuj - stąd wrażenie liczenia od nowa. Teraz, gdy ustawienia stoją ok. pół sekundy, dokładny wynik liczy się w tle już podczas podglądu; Zastosuj z tymi samymi ustawieniami bierze gotowy wynik (albo dokańcza trwające liczenie) zamiast zaczynać od początku.

### 0.5.45 — Wymiary jako linie konstrukcyjne, przyciąganie przy przesuwaniu, porządek w Obiektach

- **Wymiar - „Rozsuń oba po równo”**: wpisany odstęp przesuwa oba wybrane kształty po połowie (środek między punktami stoi). Bez zaznaczenia - jak dotąd przesuwa się kształt drugiego punktu.
- **Wymiar zostaje na polu roboczym** jako purpurowa przerywana linia konstrukcyjna z wartością (⇔ - wymiar rozsuwany po równo). Idzie za kształtami, gdy się przesuwają; nie jest geometrią (nie trafia do eksportu ani operacji).
  - klik w wartość - pole do wpisania nowego wymiaru (Enter zatwierdza, Esc anuluje);
  - zaznaczona linia + przytrzymany prawy przycisk myszy - przeciąganie przesuwa kształty wzdłuż linii, wymiar zmienia się na żywo, puszczenie zapisuje odległość;
  - Delete usuwa samą linię - ustawiony odstęp zostaje (Cofnij przywraca linię).
- **Lista Obiekty**: osobne pozycje „Linie konstrukcyjne” oraz STEP (także BREP), STL, SVG i DXF dla obiektów z importu - obok Szkiców, Tekstów i Brył. Rodzaj pliku zapisuje się w projekcie.
- **Przyciąganie przy przesuwaniu myszą** (Przesuń - strzałki, kwadraty płaszczyzn, chwycony obiekt), dla szkiców i brył: środek okręgu na środek okręgu (także otwory brył), środki zamkniętych kształtów, wierzchołki, równoległe proste w jednej linii i styczność (okrąg - prosta, okrąg - okrąg). Pomarańczowy znacznik pokazuje, co złapano; Alt - bez przyciągania. Pola X / Y / Z mają teraz 4 miejsca po przecinku.

### 0.5.44 — Narzędzia szkicu: lustro, połącz, wymiar; strzałki w Przesuń / Obróć

- **Podświetlenie szkicu pod kursorem**: bez wybranego narzędzia oraz w Przesuń / Obróć (zanim wybierzesz obiekt) szkic pod kursorem świeci się na pomarańczowo - widać, który szkic zaznaczysz, przesuniesz albo obrócisz.
- **Grupy na liście Obiekty z Shift**: Shift (albo Ctrl) + klik w nazwę grupy dodaje wszystkie jej obiekty do zaznaczenia - także na polu roboczym - więc można zaznaczyć kilka grup naraz; ponowny Shift + klik grupę odznacza. Nagłówek zaznaczonej grupy jest wyróżniony.
- **Lustro szkicu** (górny pasek, zakładka Szkic, obok Zaokrąglenia): klikasz kształty, wskazujesz prostą linię szkicu albo oś poziomą / pionową i Enter. Odbicie jako kopia (albo bez oryginału); połowa profilu z odbiciem staje się jednym zamkniętym szkicem.
- **Połącz szkice**: osobne linie (np. cztery boki kwadratu) albo kilka szkiców z jednej płaszczyzny stają się jednym szkicem z ciągłym obrysem - Ofset odsuwa cały kwadrat, a zaokrąglenie narożników i wyciągnięcie działają na całość. Zaznaczone wcześniej szkice trafiają do narzędzia od razu; „Zaznacz wszystkie w tym szkicu”.
- **Wymiar**: kliknij dwa punkty (koniec linii, środek okręgu / łuku, środek odcinka), wpisz odstęp - kształt drugiego punktu przesuwa się na tę odległość (najkrótsza, poziomo albo pionowo), z podglądem. Klik w samą linię / okrąg / prostokąt otwiera jego wymiary (długość, średnica, szerokość…), dwa końce pojedynczej linii zmieniają jej długość. Kształty z wymiarami zachowują je po przesunięciu.
- **Strzałki klawiatury w Przesuń / Obróć**: wybierz kierunek X / Y / Z (wiersz „Strzałki” albo chwyć uchwyt osi) - → / ↑ przesuwają lub obracają o krok, ← / ↓ w drugą stronę, Shift ×10; krok ustawiasz obok.
- Wszystkie nowe narzędzia są na górnym pasku (boczny pasek się nie wydłuża) i można je dodać do Ulubionych; kroki historii „Połączenie szkiców” i „Lustro szkicu” cofają się i przeliczają jak inne.

### 0.5.43 — Zaokrąglenie narożników szkicu na górnym pasku

- **Zaokrąglenie / faza narożników szkicu przeniesione na górny pasek** (zakładka Szkic, zaraz za „Wyrównaj rozmiar”). Boczny pasek kształtów szkicu jest o jeden przycisk krótszy - ostatnie narzędzie znów mieści się nad paskiem zadań Windows.
- W otwartym szkicu przycisk włącza / wyłącza narzędzie; poza szkicem otwiera szkic zaznaczonego kształtu (od razu z narzędziem) albo prosi o wskazanie płaszczyzny. Można je też dodać do Ulubionych. Działanie narzędzia bez zmian.

### 0.5.42 — TWIST: optymalizacja i testy końcowe (etap 10)

- **Anulowanie długich obliczeń**: Esc albo Anuluj w trakcie skręcania przerywa liczenie od razu (między krokami Open CASCADE), bryła zostaje bez zmian. Bryła źródłowa jest kopiowana przed liczeniem w tle - wątek roboczy nie zapisuje nic w kształcie, który wyświetla okno.
- **Szybsze skręcanie dużych brył**: kontrola odchyłki rzutuje punkty tylko na pobliskie ściany (np. 9,7 s → 0,8 s), bryły z otworami nieprzelotowymi i kieszeniami zszywane od razu w całość bez operacji logicznej; przy wyniku, którego inna tolerancja zszycia nie poprawi, bez zbędnych powtórzeń.
- **Podgląd**: wspólne wierzchołki i pojedyncza precyzja (pamięć pociętej siatki ok. 2,7× mniejsza), pamięć ostatnich ustawień (powrót do nich bez ponownego liczenia), duże siatki liczone w tle, mniej szczegółów podczas przeciągania uchwytów, wszystkie krawędzie obracane naraz; pamięć zwalniana po wyjściu z narzędzia.
- **Ponowne skręcanie tej samej bryły** wokół tej samej osi: jedno złożone skręcenie kształtu źródłowego (kąty się sumują) - wcześniej było odrzucane. Inna oś - komunikat.
- Poprawka: skręcenie nie pomija fragmentu, w którym dwa skręcenia mają ten sam kąt na końcach i w środku (złożenia).
- Komunikat o samoprzecięciu podpowiada też przyczynę (ścianka o zerowej grubości, otwór dotykający krawędzi).

### 0.5.41 — TWIST: uchwyty zakresu i gładkie przejścia (etap 9)

- **Uchwyty zakresu skręcania**: dwie niebieskie strzałki na osi (istniejący system uchwytów programu) przy początku i końcu zakresu - przeciąganie przesuwa początek / koniec (pola „Zakres skręcenia” zmieniają się razem z nimi, koniec nie przeskoczy początku). Granice zakresu widać na osi jako okręgi.
- **⇄ Odwróć** przy kącie - odwraca kierunek skręcania. Dalej: odwrócenie osi, osie dowolne (2 punkty, krawędź, walec), zakotwiczenie początku / środka / końca, rozkłady liniowy / płynny / progresywny.
- **Podgląd na żywo** przy każdej zmianie: kąt, pierścień, strzałki zakresu, pola zakresu, rozkład, zakotwiczenie, oś, kierunek.
- **Gładkie przejścia**: krzywa prowadząca dokładniejsza - rozkład płynny przechodzi w nieskręconą część bryły stycznie (załamanie powierzchni ≤ 0,001°), obliczenia przy tym szybsze. Liniowy (na obu granicach) i progresywny (na końcu) mają załamanie wynikające z ich przebiegu.

### 0.5.40 — TWIST w historii: wszystkie parametry, edycja kroku, biblioteka (etap 8)

- **Krok „Skręcenie (TWIST)” zapisuje wszystkie parametry**: bryłę źródłową, oś (rodzaj osi oraz wyznaczony punkt i kierunek), kąt, zakres (od–do), rozkład, tryb zakotwiczenia i tolerancję. Starsze kroki z wersji 0.5.37–0.5.39 otwierają się i przeliczają jak dawniej (zakotwiczenie na początku, tolerancja 0,01 mm).
- **Nowe pola w okienku TWIST** (krok 3 „Zakres i rozkład”): zakres w % długości, rozkład (liniowy / płynny / progresywny), zakotwiczenie (początek / środek / koniec - który przekrój stoi w miejscu), tolerancja w mm. Podgląd na żywo uwzględnia wszystkie.
- **Ponowna edycja**: dwuklik w krok na pasku historii albo w skręconą bryłę otwiera TWIST z parametrami kroku na modelu sprzed niego; Zastosuj zastępuje krok, dalsze kroki (np. przesunięcie) przeliczają się same; Anuluj / Esc - bez zmian. Cofnij / ponów, zapis i odczyt projektu (także kompaktowy) zachowują parametry i geometrię.
- **Biblioteka**: skręcona bryła pamięta parametry i kształt sprzed skręcenia (przesuwane i obracane razem z nią); po wstawieniu z biblioteki dwuklik pozwala zmienić skręcenie - bryła przebudowuje się z kształtu źródłowego, a nie skręca już skręconej.

### 0.5.39 — TWIST: modele z plików STEP (etap 7)

- **TWIST na bryłach z importu STEP** (bez historii modelu), przez istniejący import programu: także gdy płaskie ściany są zapisane w pliku jako powierzchnie NURBS (rozpoznawanie płaszczyzn GeomLib_IsPlanarSurface) i przy większych tolerancjach z pliku (tolerancje kontroli dopasowane do bryły, dokładne całkowanie pól i objętości).
- **Model wielobryłowy**: skręcana jest tylko wskazana bryła; gdy zaznaczone było całe złożenie, program przypomina, że skręci jedną. Pozostałe bryły, nazwy, kolory, foldery i kolejność na liście zostają bez zmian.
- **Dalsza edycja wyniku zwykłymi narzędziami**: poprawka orientacji skręconej bryły (była oznaczona jako odwrócona - zaokrąglenia i fazy krawędzi na niej się nie udawały). Sprawdzone: odejmowanie, łączenie, część wspólna, zaokrąglenie / faza każdej krawędzi, przesuwanie, ponowny eksport STEP całego modelu, cofanie.

### 0.5.38 — TWIST: otwory, kieszenie i puste przestrzenie (etap 6)

- **TWIST skręca bryły z otworami przelotowymi i nieprzelotowymi, kieszeniami, pogłębieniami, stopniami i pustymi przestrzeniami wewnątrz** - gdy wszystkie ściany biegną wzdłuż osi skręcenia albo są do niej prostopadłe.
- Bryła dzielona jest na warstwy o stałym przekroju (granice - poziomy den otworów, kieszeni i stopni). Przekrój warstwy to dokładny przekrój B-Rep (łuki zostają łukami), każda warstwa skręca się jak graniastosłup (powierzchnie B-spline z kontrolą odchyłki), warstwy łączą się operacją logiczną Open CASCADE - wspólne krawędzie i ściany są odtworzone, ściany tej samej płaszczyzny scalone.
- Każdy otwór skręca się o lokalny kąt w swoim miejscu; otwory nie są zamykane, małe szczegóły zostają (np. otwór Ø0,4 mm), pusta przestrzeń wewnątrz zostaje osobną powłoką z właściwą orientacją.
- Kontrola jak dotąd: poprawność, zamknięte powłoki (tyle, ile w oryginale), samoprzecięcia, objętość, odchyłka do 0,01 mm. Bryły nieobsługiwane (otwór poprzeczny, fazy, ściany ukośne, kula) - komunikat, bryła bez zmian.

### 0.5.37 — TWIST: skręcanie brył B-Rep o stałym przekroju (etap 5)

- **Zastosuj skręca prawdziwą bryłę** (Open CASCADE): przekrój bryły (podstawa, także z otworami) przeciągany wzdłuż osi z obrotem prowadzonym linią śrubową - skręcone ściany boczne to powierzchnie B-spline (NURBS), podstawy płaskie, wszystko zszyte w jedną zamkniętą bryłę zorientowaną na zewnątrz. Wynik to zwykła bryła programu: krok historii „Skręcenie (TWIST)”, cofnij / ponów, zapis projektu, eksport STEP, dalsze operacje.
- **Kontrola wyniku**: BRepCheck_Analyzer, jedna bryła z zamkniętą powłoką, brak samoprzecięć (BRepAlgoAPI_Check), ta sama objętość, odchyłka od dokładnego skręcenia silnikiem TWIST najwyżej 0,01 mm (w testach ok. 0,00001 mm). Gdy coś się nie zgadza - komunikat, bryła bez zmian.
- Kąty 0°, 90°, 180°, 360°, 720° i ujemne; osie z etapu 2 (także odwrócone). Silnik obsługuje też zakres i rozkłady Smoothstep / progresywny (pola w oknie jeszcze nie ma).
- **Na razie tylko bryły o stałym przekroju wzdłuż osi**: prostopadłościan, graniastosłup, walec, z otworami wzdłuż osi. Inne bryły są odrzucane z komunikatem.
- Poprawka: ikona kroku „Zaokrąglenie szkicu” / „Fazowanie szkicu” na pasku historii (była pusta od 0.5.32).

### 0.5.36 — TWIST: szybki podgląd skręcania (etap 4)

- **Podgląd na żywo** w narzędziu TWIST: zielona skręcona bryła w miejscu oryginału. Liczony na kopii siatki wyświetlania silnikiem z etapu 3 - bryła B-Rep i jej siatka w projekcie pozostają bez zmian.
- Wpisanie kąta w polu i przeciąganie pierścienia od razu odświeża podgląd; zmiana osi, kierunku i bryły też.
- Anuluj, Esc i zmiana narzędzia przywracają oryginalny widok. Zastosuj nadal nie zmienia modelu - podgląd nigdy nie jest zapisywany jako bryła ani do projektu.
- Płynność: kopia siatki jest cięta warstwami prostopadłymi do osi raz dla bryły i osi (bez szczelin między trójkątami), a każda zmiana kąta tylko obraca gotowe punkty; zmiany zbierane do jednej klatki, ograniczona liczba trójkątów podglądu. Rysuje istniejący renderer programu.

### 0.5.35 — TWIST: silnik matematyczny skręcania (etap 3)

- **Nowy moduł obliczeń skręcania** (`rccad/twist_math.py`, sam numpy - oddzielony od Open CASCADE i od okna): obrót punktów wokół dowolnej osi 3D o kąt zależny od położenia wzdłuż osi, theta(t) = kąt · f((t - t0) / L). Dla osi Z: x' = x·cos θ - y·sin θ, y' = x·sin θ + y·cos θ, z' = z.
- Kąt dodatni i ujemny, kąty powyżej 360° (do 100 obrotów), skręcanie całej długości bryły albo tylko wybranego zakresu - przed zakresem bez obrotu, za nim pełny kąt, na granicach ciągle.
- Rozkłady: liniowy, płynny Smoothstep (łagodny początek i koniec), progresywny (narasta ku końcowi; wykładnik > 1).
- Walidacja parametrów z komunikatami po polsku (zerowa oś, kąt nieskończony / za duży, zakres o zerowej długości lub odwrócony, nieznany rozkład).
- Połączenie z osią bryły z etapu 2 (oś i długość bryły wzdłuż osi z Open CASCADE).
- Bryły, okno TWIST i projekty bez zmian - deformacja brył dochodzi w kolejnym etapie.

### 0.5.34 — TWIST: oś skręcenia i manipulator (etap 2)

- **Oś skręcenia widoczna w 3D**: pomarańczowa linia przez całą bryłę ze strzałką kierunku.
- **Wybór osi** (krok „Oś skręcenia”): Globalna X / Y / Z przez środek bryły (domyślnie Z), Lokalna - własne osie bryły (główne osie bezwładności Open CASCADE przez środek masy, obracają się razem z bryłą), 2 punkty (narożnik, punkt krawędzi albo powierzchni), Krawędź (prosta krawędź B-Rep), Walec (oś powierzchni walcowej - otwór, wałek). Wskazywany element podświetla się pod kursorem.
- **Odwróć kierunek osi** - zmienia zwrot osi (kąt dodatni = obrót prawoskrętny wokół strzałki osi).
- **Manipulator obrotowy** (pierścień z systemu uchwytów programu) przy końcu bryły: łuk ze strzałką pokazuje kierunek i wartość skręcenia, przeciąganie pierścienia zmienia kąt.
- Nadal bez deformacji geometrii - Zastosuj sprawdza wybór, oś i kąt, model i historia zostają bez zmian.

### 0.5.33 — TWIST: skręcanie brył (etap 1)

- **Nowe narzędzie w zakładce Edycja: TWIST – Skręcanie brył** (przycisk z ikoną obok Pochylenia ścianki; można je też dodać do Ulubionych).
- Panel w stylu programu: krok „Bryła”, kąt skręcenia w stopniach (domyślnie 90°), oś X / Y / Z, stan wyboru, Zastosuj / Anuluj.
- Bryłę wybiera zwykłe zaznaczenie: zaznaczona przed włączeniem narzędzia albo kliknięta na polu roboczym (podświetlenie pod kursorem jak w innych narzędziach). Szkice są pomijane.
- Enter = Zastosuj, Esc = Anuluj (także gdy kursor stoi w polu kąta).
- Etap 1: bez deformacji geometrii - Zastosuj sprawdza wybór i parametry, model i historia zostają bez zmian.

### 0.5.32 — Zaokrąglenie i faza narożników szkicu

- **Nowe narzędzie w zakładce Szkic (obok Ofsetu): Zaokrąglenie / faza narożników** - działa jak Edycja → Zaokrąglij / Fazuj, tylko na liniach szkicu. Okienko: Zaokrąglij / Fazuj, promień albo odległość fazy (z obrazkiem), stan wyboru, Zastosuj / Zamknij.
- **Wybór narożników**: kliknięcie narożnika (miejsca, gdzie spotykają się dwie linie) dodaje go - pomarańczowa kropka; ponowne kliknięcie albo Shift + klik odznacza; dwuklik w linię zaznacza wszystkie narożniki kształtu. Narożnik pod kursorem podświetla się. Można wybierać narożniki kilku kształtów naraz.
- **Podgląd na żywo** (pomarańczowa przerywana linia) i **pomarańczowa strzałka** przy ostatnio klikniętym narożniku - przeciąganie zmienia promień / fazę. Za duży promień - komunikat w okienku zamiast podglądu.
- **Enter / Zastosuj** zmienia kształt szkicu (ten sam szkic, ta sama nazwa) - krok historii „Zaokrąglenie szkicu” albo „Fazowanie szkicu” (cofanie, edycja kroku, zapis projektu). Esc czyści wybór. Działa na prostokątach, wielokątach i łamanych (otwartych i zamkniętych, także z łukami), w każdej płaszczyźnie i na ścianach brył; zaokrąglony kształt wyciąga się jak każdy szkic.
- Szkic zmieniony wcześniej w historii (np. inny wymiar prostokąta) - zaokrąglenie trafia w ten sam narożnik.

### 0.5.31 — Przekładnie: integracja i optymalizacja (etap 8)

- **Szybsze duże koła (100-300 zębów)**: zęby skośne - jeden ząb przeciągany śrubowo, pozostałe jako obrócone kopie (koło 300 zębów: bryła ok. 5 s zamiast 13 s), szybsze zszycie (krawędzie kół pokrywają się jedna do jednej), kontrola bryły raz zamiast dwa razy. Prostopadłościan otaczający koła liczony ze wzoru (1-2 ms zamiast do 2,6 s) - szybsze wyświetlanie i pomiary. Koło skośne 300 zębów razem z siatką: ok. 9 s zamiast 23 s.
- **Pamięć podręczna**: zarysy zębów i zarysy kół (zmiana szerokości, otworu, piasty i kolejne próby korekcji w parze kół nie liczą zarysu od nowa), gotowe bryły i siatki kół - przeliczanie historii, cofanie i edycja jednego koła nie przebudowują pozostałych; koła w położeniu dostają przesuniętą siatkę zamiast nowej.
- **Poprawki**: para kół wstawiona z biblioteki obok oryginału - symulacja łączy koła z tej samej kopii; usunięcie koła w trakcie animacji (np. cofnięcie) zatrzymuje symulację.
- Test końcowy całego modułu: wszystkie cztery rodzaje kół i pary w jednym projekcie, edycja, zapis i ponowne otwarcie, eksport / import STEP, biblioteka, symulacja.

### 0.5.30 — Przekładnie: symulacja kinematyczna (etap 7)

- **Nowe narzędzie Przekładnie → Symulacja przekładni**: wybór pary (koło pary z zaznaczenia albo kliknięcia - drugie znajduje się samo; albo dwa dowolne koła z generatora), Start / Stop (Enter), Reset, prędkość wejściowa (obr/min), kierunek, koło napędzające i tempo animacji.
- **Kinematyka**: koła obracają się wokół własnych osi w przełożeniu - para zewnętrzna przeciwnie, z wieńcem w tę samą stronę; stała odległość osi, zachowana faza zębów (także po wielu obrotach). Ramka: przełożenie, prędkość wejściowa i wyjściowa z kierunkami, odległość osi, kąt obrotu.
- **Bez przebudowy geometrii**: animacja zmienia tylko macierze brył w widoku; model, historia i bryły B-Rep zostają bez zmian, wyjście z narzędzia przywraca położenie.
- **Kontrola kolizji**: w każdej klatce przekroje czołowe kół (dokładny zarys, zęby skośne na dole i u góry) nie mogą się przenikać; po wyborze pary przegląd całej podziałki zęba z najmniejszym odstępem zębów. Niezgodne koła (moduł, kąt przyporu, kąt pochylenia, kierunki skrętu, nierównoległe osie) - komunikat.

### 0.5.29 — Przekładnie: para kół walcowych (etap 6)

- **Nowe narzędzie Przekładnie → Para kół walcowych**: para zewnętrzna albo koło z wieńcem. Liczba zębów obu kół albo przełożenie (liczba zębów koła 2 dobiera się sama), moduł, kąt przyporu, kąt pochylenia, szerokość, luz, odległość osi, otwory.
- **Zazębienie liczone samo**: przełożenie, odległość osi (dobrana sama albo wpisana), toczny kąt przyporu, korekcje zarysu (najmniejsze bez podcięcia i interferencji; przy wpisanej odległości osi - dobrane do niej), kierunki skrętu (para zewnętrzna - przeciwne, z wieńcem - ten sam). Koła ustawiają się w zazębieniu (ząb naprzeciw wrębu), w jednej grupie listy obiektów.
- **Kontrola**: interferencja (głowa jednego koła poniżej ewolwenty drugiego), podcięcie, zaostrzenie, wskaźnik przyporu, luz wierzchołkowy, różnica liczby zębów wieńca. Ramka: przełożenie, odległość osi, kąt przyporu tocznego, wskaźniki przyporu i wymiary obu kół.
- **Pola zależne**: zmiana liczby zębów koła 1 aktualizuje koło 2 (tryb przełożenia) albo przełożenie (tryb liczby zębów); kierunek skrętu koła 2 wynika z koła 1.
- **Podgląd na żywo, Podgląd dokładny, Zastosuj** jak przy jednym kole; dwuklik w koło pary albo Edytuj na kroku otwiera okno pary - zmiana przebudowuje oba koła.
- Sprawdzone geometrią: zarysy obu kół w zazębieniu nie przecinają się, a odstęp boków równa się zadanemu luzowi (dla zębów skośnych na całej szerokości, także z wieńcem).
- Szybsze liczenie zarysu koła wewnętrznego (2 ms zamiast 84 ms).

### 0.5.28 — Przekładnie: podgląd na żywo i edycja kół (etap 5)

- **Podgląd na żywo**: po otwarciu okna Koła walcowe zielony podgląd widać od razu i odświeża się przy każdej zmianie modułu, liczby zębów, szerokości i innych pól - szybki podgląd (siatka z silnika, 10-80 ms także przy 200 zębach). Przycisk Podgląd pokazuje dokładną bryłę B-Rep; Zastosuj tworzy dokładną bryłę.
- **Edycja kół**: dwuklik w koło w widoku albo Edytuj / dwuklik na kroku „Koło zębate” w historii otwiera generator z zapisanymi parametrami. Zmiana zastępuje krok; dalsze kroki (np. przesunięcie) zostają. Koło wstawione z biblioteki przebudowuje się w tym samym miejscu (położenie koła zapamiętywane przy przesuwaniu, obracaniu, dopasowaniu).
- **Parametry w projekcie i bibliotece**: zostają po zapisie i ponownym otwarciu.
- **Przebudowa tylko zmienionych kół**: gotowe bryły kół są pamiętane według parametrów - przeliczanie historii nie buduje drugi raz kół, których parametry się nie zmieniły.

### 0.5.27 — Przekładnie: zęby skośne i koła wewnętrzne (etap 4)

- **Zęby skośne - prawdziwa geometria śrubowa**: przekrój czołowy (dokładna ewolwenta) przeciągany wzdłuż osi z obrotem prowadzonym linią śrubową o skoku zęba L = π·d / tg β; boki zębów to ewolwentowe powierzchnie śrubowe (odchyłka od wzoru poniżej 0,00001 mm). Regulowany kąt pochylenia i kierunek skrętu (prawy / lewy). Ramka pokazuje skok linii zęba i skręt na szerokości.
- **Wszystkie cztery rodzaje uzębienia jako bryły B-Rep**: proste i skośne, zewnętrzne i wewnętrzne. Otwór, rowek wpustowy i piasta - proste także w kole skośnym.
- **Koło wewnętrzne**: średnica zewnętrzna pierścienia; kontrola grubości obręczy wg ISO 6336-3 (ostrzeżenie poniżej 1,2 wysokości zęba, błąd poniżej modułu); średnica dobrana sama daje pełną nośność. Ramka pokazuje grubość obręczy.
- **Bez operacji logicznych**: boki zębów jednym przeciągnięciem, dno i obrócona góra, otwór i piasta - zszyte w jedną szczelną powłokę. Każda bryła sprawdzana (poprawność, szczelność, orientacja); STEP po zapisie i odczycie - ta sama objętość i liczba ścian dla wszystkich rodzajów.

### 0.5.26 — Przekładnie: pełne koła o zębach prostych (etap 3)

- **Koła walcowe jako bryły B-Rep**: Zastosuj tworzy koło o zębach prostych (zewnętrzne albo wewnętrzne - wieniec) jako zwykłą bryłę - krok historii „Koło zębate” z parametrami. Dwuklik w krok otwiera okno z wartościami; zmiana zastępuje krok, dalsze kroki (np. przesunięcie) zostają. Koło działa z cofaniem, zapisem projektu, biblioteką i eksportem STEP.
- **Szerokość, otwór, piasta i rowek wpustowy**: rowek wg DIN 6885-1 dobierany do średnicy otworu (albo własne wymiary), przez koło i piastę.
- **Wydajność**: wszystkie zęby, otwór i rowek powstają jednym wyciągnięciem przekroju - bez operacji logicznych; piasta węższa niż stopy zębów doklejana zszyciem (też bez operacji logicznych), szersza - jedną sumą. Koło z 20 zębami: ok. 0,15 s, ze 150-200 zębami i piastą: 2-3 s (w tle).
- **Kontrola bryły**: każde koło jest sprawdzane - poprawność (BRepCheck), jedna bryła z jedną zamkniętą powłoką (szczelność: każda krawędź między dwiema ścianami), orientacja na zewnątrz. STEP po zapisie i odczycie: ta sama objętość i liczba ścian.
- **Podgląd** liczy się w tle i odświeża sam przy zmianie pól. Zęby skośne - w kolejnym etapie.

### 0.5.25 — Przekładnie: silnik kół walcowych (etap 2)

- **Wymiary koła**: średnice podziałowa, zasadnicza, głów i stóp, podziałki normalna, czołowa i zasadnicza, grubość zęba (normalna, czołowa, na kole zasadniczym), wrąb, korekcja zarysu; przy zębach skośnych moduł normalny i czołowy oraz czołowy kąt przyporu.
- **Prawdziwy zarys ewolwentowy w Open CASCADE**: boki - ewolwenta okręgu zasadniczego (krzywa B-spline przez punkty ze wzoru, z dokładnymi stycznymi; odchyłka poniżej 0,000001 mm), wierzchołek i dno wrębu - dokładne łuki okręgów głów i stóp.
- **Połączenie stopy zęba z obtaczania**: przejście do dna wrębu to trochoida - obwiednia zaokrąglenia zębatki-narzędzia ISO 53 (stopa 1,25·m, zaokrąglenie 0,38·m), styczna do ewolwenty. Koło wewnętrzne: łuk styczny do ewolwenty i okręgu stóp.
- **Wykrywanie podcięcia z geometrii**: przy podcięciu trochoida wcina się w ewolwentę i zarys przechodzi przez ich przecięcie (jak przy prawdziwym nacinaniu); program podaje najmniejszą korekcję, która usuwa podcięcie. Wykrywa też zaostrzony ząb, zachodzące na siebie przejścia stóp, brak ewolwenty i inne niepoprawne parametry.
- Panel Koła walcowe pokazuje dodatkowo podziałkę, grubość zęba i podcięcie stopy. Bryła koła 3D - w kolejnym etapie.
- Zarys sprawdzony niezależną symulacją nacinania zębatką (różnica pola zęba poniżej 0,01%).

### 0.5.24 — Przekładnie: koła walcowe (etap 1)

- **Nowa zakładka Przekładnie → Koła walcowe**: panel z wyborem rodzaju uzębienia (proste zewnętrzne, skośne zewnętrzne, proste wewnętrzne, skośne wewnętrzne) i polami: moduł, liczba zębów, kąt przyporu, kąt pochylenia i kierunek skrętu (tylko zęby skośne), szerokość koła, korekcja zarysu, luz międzyzębny, średnica otworu i piasta (koło zewnętrzne) albo średnica wieńca (koło wewnętrzne).
- **Walidacja na bieżąco**: błędne pole ma czerwoną ramkę, ostrzeżenie pomarańczową; pod polami wymiary koła (średnice podziałowa, głów, stóp, zasadnicza, wysokość zęba) i opis błędów - m.in. podcięcie stopy, zaostrzony ząb, za mało zębów koła wewnętrznego, za duży otwór, piasta węższa niż otwór.
- **Podgląd, Zastosuj, Anuluj**: na tym etapie sprawdzają parametry (bryła koła - w kolejnym etapie); Anuluj przywraca pola sprzed otwarcia. Narzędzie można dodać do Ulubionych, opis jest w Pomocy.
- Obliczenia są w osobnym silniku `rccad/gears` (bez interfejsu) - ten sam posłuży później przekładniom planetarnym i zębatkowym.

### 0.5.23 — szybka Różnica z STL

- **Szybsze wycinanie STL**: popiersie STL w bryle z projektu bl_d: ok. 4 s zamiast ok. 27 s (na 2 rdzeniach; na większej liczbie rdzeni szybciej). Wynik dalej jest bryłą matematyczną.
- **Podgląd od razu**: podgląd Różnicy z STL liczony samą operacją na siatkach (ok. 0,1 s zamiast ok. 12 s). Bryła jest budowana tylko raz, przy Zastosuj, a gotowy wynik zostaje zapamiętany - ponowne liczenie tej samej pary nie trwa.
- **Liczy się kształt, nie każdy trójkąt**: część siatki wchodząca w bryłę jest upraszczana z dokładnością 0,05 mm (mniej niż dokładność druku) - w przykładzie 6754 zamiast 11 140 trójkątów. Bryła z siatki powstaje od razu ze wspólnych krawędzi (0,4 s zamiast 7,6 s zszywania), a operacja logiczna liczy się równolegle na wszystkich rdzeniach.
- **Bez siatki linii na wyniku**: krawędzie między prawie płaskimi trójkątami nie są rysowane (jak przy samym STL) - ostre krawędzie zostają.
- **Szybsze wyświetlanie brył z wieloma ściankami** (każdych, nie tylko po STL): przygotowanie krawędzi do rysowania dla bryły z 6600 ściankami 0,4 s zamiast 2,5 s.

### 0.5.22 — Różnica z STL zawsze daje bryłę matematyczną

- **Naprawa Różnicy z STL**: przy złożonej siatce (np. płytka z elementami) bryła po wycięciu zamieniała się w siatkę i traciła wszystkie możliwości bryły. Teraz wynik zawsze zostaje bryłą matematyczną (BREP) - tylko bez materiału, który wyciął kształt STL - i działają na niej wszystkie operacje programu.
- **Jak to działa**: siatka jest przycinana do kształtu bryły (poszerzonego minimalnie o ok. 0,05 mm, żeby ściany siatki nie leżały dokładnie na ścianach bryły) - zostaje tylko to, co naprawdę wchodzi w bryłę (w przykładzie z płytką esp32: ok. 2900 z 309 tys. trójkątów). Ten kawałek jest zamieniany w bryłę z płaskich ścian i odejmowany zwykłą operacją logiczną. Płytka esp32 i płyta 80 x 50 mm: ok. 5,5 s za pierwszym razem, ok. 3,5 s kolejne (wynik poprawny, objętość zgodna co do 0,001 mm³).

### 0.5.21 — odbicie lustrzane siatek STL

- **Odbicie lustrzane STL**: siatka odbija się względem wskazanej ściany (także ścianki innej siatki STL) - wcześniej powstawała tylko kopia w tym samym miejscu, bo siatka trafiała do procesu liczącego bez swoich trójkątów. Teraz trójkąty są odbijane bezpośrednio (300 tys. trójkątów ok. 0,5 s), ścianki zostają skierowane na zewnątrz, a podgląd pokazuje odbitą siatkę od razu. Opcja „Zachowaj oryginał” zostawia wzorzec.
- Zawiera zmiany z 0.5.20: Boolean → Różnica z STL, Połącz z siatkami STL, szybkie Dopasowanie i Wyrównanie.

### 0.5.20 — Różnica z STL, Połącz z siatkami, szybkie Dopasowanie i Wyrównanie

- **Boolean → Różnica z STL** (nowa operacja): z bryły wycina się kształt siatki STL - ta część siatki, która wchodzi w bryłę. Tylko w tę stronę (siatka nie jest bryłą matematyczną, więc nie może być bazą). Opcja „Zachowaj siatkę STL” zostawia siatkę na polu roboczym. Siatka jest zamieniana w zamkniętą objętość (zamknięte części siatki - np. elementy złożenia - osobno, potem razem; otwarte części są pomijane z informacją) i przycinana do obszaru bryły. Gdy ten kawałek jest prosty (do 1500 płaskich ścian - np. kołek, wspornik, wydruk), staje się bryłą z płaskich ścian i wynik zostaje zwykłą bryłą. Gdy jest bardzo złożony (np. cała płytka z elementami), odejmowanie liczy się na siatkach (ok. 2 s, kolejne razy ok. 0,3 s) i wynik jest siatką - program o tym informuje. Podgląd wyniku przed zatwierdzeniem.
- **Połącz** (Edycja) działa z siatkami STL: bryły zwykłe, ze STEP i siatki STL można połączyć nietrwale - zaznaczają się i przesuwają razem, a Rozłącz je rozdziela.
- **Dopasowanie i Wyrównanie wielokrotnie szybsze**: podgląd i zatwierdzenie wysyłały całą bryłę do procesu liczącego, kopiowały ją i sprawdzały od nowa. Teraz liczona jest tylko macierz położenia: podgląd pokazuje gotową siatkę w nowym miejscu (natychmiast), a zatwierdzenie zmienia tylko położenie bryły (bez kopiowania geometrii i bez liczenia siatki od nowa).

### 0.5.19 — ścianki siatek STL: szkic, Dopasowanie, Wyrównanie, Kolor

- **Płaskie ścianki STL działają jak ściany bryły**: program rozpoznaje płaski obszar siatki pod kursorem (połączone trójkąty w jednej płaszczyźnie: normalna do 0,5°, odległość do 0,02% wielkości modelu) i buduje z jego obrysu prawdziwą płaską ścianę (z otworami). Na takiej ściance można postawić szkic (Szkic → kliknij ściankę), użyć Dopasowania i Wyrównania (Edycja) w obie strony - siatka do bryły i bryła do siatki - oraz wskazać ją jako płaszczyznę odbicia.
- **Kolor**: siatki STL można kolorować tak jak bryły.
- **Szybkość**: dane do wskazywania ścian liczą się raz na model (dla 300 tys. trójkątów ok. 0,4 s), potem wskazanie ścianki trwa zwykle kilka setnych sekundy, a ściana raz zbudowana jest zapamiętywana. Dopasowanie i Wyrównanie siatki tylko zmieniają jej położenie (trójkąty nie są kopiowane).
- Ograniczenia siatki: ścianki zakrzywione (walce, zaokrąglenia) to w STL wiele małych płaskich trójkątów - wskazuje się wtedy pojedynczy płaski fragment. Operacje brył na samej siatce (wycięcie, zaokrąglenie, połączenie) nie są możliwe - do tego potrzebny jest model STEP.

### 0.5.18 — płynne przesuwanie dużych modeli STEP / STL, STL w Bibliotece, szybszy import

- **Przesuń / Obróć bez zacinania**: zatwierdzenie przesunięcia wysyłało cały model do procesu liczącego i z powrotem (dla STL z 300 tys. trójkątów odczyt wyniku trwał ok. 2,5 s), a potem liczyło siatkę każdej bryły od nowa. Teraz przesunięcie i obrót zmieniają tylko położenie kształtu (bez kopiowania geometrii), a gotowa siatka jest przesuwana: STL ok. 1 s zamiast 3 s, złożenie STEP z 810 częściami ok. 2 s.
- **Przeciąganie złożeń w czasie rzeczywistym**: części z jednego folderu rysowane są razem (jedna paczka). Przy przeciąganiu paczka wypadała z rysowania i była rozbijana na setki osobnych elementów - obraz stał, a potem przeskakiwał. Teraz cała paczka przesuwa się jedną macierzą (np. 810 części = 2 elementy rysowania zamiast ok. 1600).
- **STL do Biblioteki**: siatkę STL z pola roboczego można zapisać w Bibliotece obiektów (wcześniej przyjmowała tylko bryły) i wstawić z powrotem; eksport z Biblioteki zapisuje ją jako STL.
- **Szybszy import**: STL ok. 2 razy szybciej (wspólne wierzchołki liczone sortowaniem liczb zamiast wierszy); STEP bez podwójnego sprawdzania części - poprawność sprawdzają równolegle procesy liczące, a uszkodzona część jest tam naprawiana (razem z wystąpieniami): złożenie E32R40T ok. 14 s zamiast 20 s na 2 rdzeniach (na komputerze z większą liczbą rdzeni szybciej).

### 0.5.17 — szybki import dużych plików STL

- **Import STL nie zawiesza programu**: wcześniej każdy trójkąt pliku STL zamieniał się w osobną ścianę bryły (plik esp32_stl ma 309 654 trójkąty), a potem całość była sprawdzana i siatkowana od nowa - program wisiał. Teraz STL wczytuje się jako jedna siatka prosto z pliku: ok. 2 s dla tego pliku.
- **Wygląd**: gładkie obszary cieniowane gładko, ostre krawędzie (powyżej 30°) i brzegi rysowane liniami jak krawędzie bryły.
- **Praca z siatką**: Przesuń i Obróć działają (trójkąty nie są kopiowane ani liczone od nowa), zapis projektu zachowuje siatkę (projekt z tym plikiem ma ok. 2,5 MB), eksport do STL działa. Zapis siatki do STEP / DXF pokazuje czytelny komunikat (te formaty wymagają powierzchni bryły).
- W oknie Obiekty siatki STL mają własną grupę „Siatki STL” (wcześniej trafiały do Szkiców).

### 0.5.16 — widok szczegółu (lupa) na rysunku technicznym

- **Nowe narzędzie Szczegół** na pasku rysunku technicznego: na rzucie wciskasz przycisk myszy w środku miejsca do powiększenia i przeciągasz - koło wyznacza obszar. Powiększony wycinek dostaje kolejną literę (A, B, C… bez I, O, Q) i idzie za kursorem, aż klikniesz w wybranym miejscu arkusza (domyślnie stawiany jest w najbliższym wolnym miejscu).
- **Oznaczenia**: przy kole na rzucie ta sama litera, pod szczegółem litera i skala, np. „A (5:1)”.
- **Powiększenie myszą**: kółko myszy nad szczegółem zmienia skalę (znormalizowane: 1,5:1, 2:1, 2,5:1, 4:1, 5:1, 10:1…). Przeciągnięcie szczegółu przesuwa go, przeciągnięcie koła na rzucie przesuwa zaznaczone miejsce, a jego brzeg zmienia wielkość. Delete usuwa szczegół.
- **Wymiary i pomiary w szczególe**: Wymiaruj, Odległość i Mierz działają w szczególe jak w zwykłym rzucie i pokazują prawdziwe mm bryły (z uwzględnieniem skali szczegółu). Krawędzie ucięte brzegiem koła można wskazać jako krawędź do pomiaru odległości, ale nie wymiaruje się ich długości.
- Szczegóły trafiają do zapisu PDF / DXF / SVG / JPG.

### 0.5.15 — import dużych złożeń STEP (np. płytka PCB z elementami)

- **Import nie przerywa się przez jedną uszkodzoną część**: wcześniej każda bryła z pliku musiała przejść sprawdzenie poprawności - jedna uszkodzona część (w pliku E32R40T jedna z 809) przerywała cały import komunikatem „nie udało się”. Teraz uszkodzona część jest naprawiana, a gdy się nie da - wczytuje się tak, jak jest w pliku (widoczna).
- **Szybciej przy powtarzających się częściach**: złożenie ma 809 brył, ale tylko 278 różnych części (ten sam element w wielu miejscach). Każda część jest sprawdzana i siatkowana raz, a jej wystąpienia dostają przesuniętą kopię siatki; duże części najpierw zgrubnie (dokładna siatka w tle).
- **Powierzchnie bez bryły też się wczytują**: modele powierzchniowe z pliku (w E32R40T 918 ścian) trafiają do jednego dodatkowego obiektu - wcześniej były pomijane.
- To samo dotyczy wstawiania plików STEP z Biblioteki.

### 0.5.14 — program nie obciąża komputera, gdy nic nie robisz

- **Naprawa liczenia w tle bez końca**: program po otwarciu projektu i po zmianach przygotowuje w tle siatki brył z kroków historii (żeby przeskoki w historii były natychmiastowe). Gdy siatka któregoś kształtu się nie udawała albo pamięć siatek była pełna, ta pętla liczyła te same kształty w kółko na wszystkich rdzeniach - bez końca, także gdy nic nie robisz (wentylator). Teraz każdy kształt jest próbowany raz, a przy pełnej pamięci przygotowanie się kończy.
- **Przygotowanie siatek tylko gdy nie pracujesz**: liczy się małymi porcjami z przerwami i czeka, gdy używasz myszy lub klawiatury.
- **Mniej procesów liczących**: domyślnie połowa rdzeni (od 2 do 6) zamiast wszystkich (do 8) - mniej ciepła przy starcie i w czasie pracy, reszta rdzeni zostaje dla okna i systemu.
- **Pasek „liczenie w tle”** sprawdza stan 5 razy na sekundę zamiast 25, gdy nic się nie liczy.
- Zawiera też zapis w tle z 0.5.13 (projekt zapisany na dysku zapisuje się sam po ok. 4 s bez ruchu myszy i klawiatury).

### 0.5.13 — zapis w tle, gdy nie pracujesz

- **Zapis w tle**: projekt, który ma już plik na dysku, po zmianie zapisuje się sam do swojego pliku - dopiero gdy przez ok. 4 s nie ruszasz myszą ani klawiaturą (zapis trwa ułamek sekundy i nie przeszkadza w pracy). Podczas trwającej operacji, przy niezatwierdzonej zmianie historii i w edycji kroku zapis czeka. Nowy projekt zapisujesz pierwszy raz sam (Zapisz) - od tego momentu działa zapis w tle.
- **Naprawa autozapisu kopii** (co 2,5 min, nazwa.autosave.rccadx): program nie zapamiętywał, że kopia jest aktualna, i zapisywał ją za każdym razem od nowa.
- **Przesuwanie folderu „Modół” w projekcie regulatora**: sprawdzone - przesunięcie 37 brył trwa ok. 1 s. Długie liczenie w wersji 0.5.11 i starszych było spowodowane rozpoznawaniem otworu pod kursorem w trybie Przesuń (do ok. 8 s na każde najechanie na obudowę) - naprawione w 0.5.12.

### 0.5.12 — płynne Przesuń / Obróć otworów, obrót widoku bez blokady, okno Obiekty

- **Przesuń / Obróć nie zawiesza się na złożonych bryłach**: w tym trybie program przy każdym najechaniu na nową ściankę sprawdza, czy to otwór. Przy otworach przechodzących do wnętrza (np. pudełko z otworami w ściankach) cała ściana wnętrza była brana za fazę otworu i sprawdzanie przechodziło przez setki ścianek - jedno najechanie trwało do 30-45 s, a pamięć wyników czyściła się co chwilę, więc liczyło się od nowa. Teraz: duża ściana z wieloma krawędziami nie jest uznawana za fazę, odrzucona ściana nie jest sprawdzana ponownie, topologia bryły i promienie są przygotowane raz, a grupa ścian otworu ma rozsądny limit. Przejazd kursorem po całym pudełku z płatkami, otworami, napisem i fasolkami: z ok. 300 s do ok. 6 s, a ponowny przejazd jest natychmiastowy.
- **Otwór sprawdza się dopiero, gdy kursor się zatrzyma** (ok. 0,2 s) - przesuwanie kursora po bryle nie blokuje programu. Kliknięcie w otwór (także wycięty fasolką) zaznacza go od razu.
- **Obrót widoku bez ograniczeń**: lewy przycisk myszy obraca widok dalej przez górę i dół (wcześniej zatrzymywał się po 180° na płaszczyźnie).
- **Okno Obiekty**: przyciski Ukryj, Wyłącz i Usuń stoją tuż za nazwą z małym odstępem, który zależy od długości nazwy (dotyczy też nagłówków grup).

### 0.5.11 — szybsze wybieranie wielu szkiców, poprawne wycinanie napisów

- **Wybieranie wielu szkiców do wyciągnięcia / wycięcia jest wielokrotnie szybsze**: każde kliknięcie liczyło od nowa obszary wszystkich szkiców w grupie (np. 16 płatków śniegu czy 105 otworów szyku), żeby znaleźć resztę grupy. Teraz grupa liczy się raz, a materiał szkicu jest zapamiętywany - na projekcie z płatkami, otworami i napisem obliczenia przy 128 kliknięciach spadły z ok. 12 s do ok. 1 s.
- **Naprawa wycinania napisów razem z innymi szkicami (błąd z 0.5.9)**: przy łączeniu profili na płasko porządkowanie ścian zmieniało krzywe liter i wycięcie zostawiało trochę materiału. Teraz suma profili zachowuje dokładnie te same krawędzie (tylko wewnętrzne podziały znikają), a profil wybrany dwa razy (obszar i cały szkic) liczy się raz. Wynik jest identyczny z wycinaniem każdego profilu osobno.
- Import z „krową”: połączenie z sześcianem nadal ok. 0,5 s zamiast 150 s.

### 0.5.10 — czyszczenie importów SVG / DXF

- **Każdy import SVG i DXF jest teraz automatycznie czyszczony i dostosowywany do programu**: usuwane są zdublowane krawędzie i zdublowane kontury (ten sam kształt narysowany kilka razy, także z różnicą do 0,02 mm), pomijane są punkty zerowej wielkości, a obwody z mikroszczelinami (do 0,05 mm) są domykane.
- **Bez utraty jakości**: krzywe (Béziery, splajny, łuki, okręgi) zostają dokładne - nic nie jest próbkowane ani upraszczane, usuwane są tylko powtórzenia i szczeliny.
- **To samo we wszystkich miejscach importu**: Plik → Importuj, import rysunku, wstawianie z biblioteki (obiekty i szkice, SVG i DXF). Pliki w bibliotece zostają w oryginalnym formacie, a czyszczenie następuje przy wstawianiu na pole robocze.

### 0.5.9 — szybkie wyciągnięcie i wycięcie importów SVG / DXF

- **Wyciągnięcie z połączeniem i wycięcie kształtów z SVG / DXF jest wielokrotnie szybsze**: sześcian z „krową” (75 profili) łączył się ok. 150 s, a teraz ok. 1 s; wycinanie „kieszeni” analogicznie. Wynik (objętość, liczba ścian) jest identyczny jak wcześniej.
- **Przyczyna**: import tworzy wiele profili (zdublowane, zagnieżdżone, nakładające się obrysy i splajny o wspólnych krawędziach). Każdy profil był osobną bryłą, a operacja logiczna kernela sprawdzała przecięcia każdej bryły z każdą (kilkaset par), co trwało minuty i zawieszało program.
- **Naprawa**: profile leżące na jednej płaszczyźnie i wyciągane tak samo najpierw łączą się płasko (suma przekrojów - szybka operacja na ścianach), a potem są wyciągane jako kilka brył i dopiero one wchodzą w operację z bryłą. Gdy suma nie zgadza się z pojedynczymi bryłami, program wraca do starej metody.

### 0.5.8 — przycisk Anuluj w historii, szybkie importy SVG / DXF

- **Przycisk „Anuluj” na pasku historii** (za „Zatwierdź zmianę”): cofa wszystkie zmiany zrobione w ostatnim wejściu do historii - projekt wraca do stanu sprzed wejścia, jakby nic nie zmieniano. Działa tylko dla ostatniego wejścia; wygasa po nowych zmianach wprost w projekcie, a po Cofnij do miejsca zmiany w historii włącza się znowu.
- **Złożone importy SVG / DXF nie przycinają programu**: wybór profili do wyciągnięcia na projekcie z kotem i krową skrócił się z ok. 23 s do ułamka sekundy, podgląd wyciągnięcia z ok. 18 s do 0,6 s (sprawdzanie odstępu szkicu od ścian bryły liczyło się przy każdym odświeżeniu podglądu). Podświetlanie profilu pod kursorem w wyciąganiu jest kilka razy szybsze (obrysy, ściany i wierzchołki szkiców liczone raz).

### 0.5.7 — siatka w szyku kołowym, przyciąganie w szkicu, pełny Przybornik

- **Szyk kołowy**: po włączeniu „Wskaż środek na modelu” na płaszczyźnie szyku pojawia się siatka z osiami współrzędnych (jak przy zakresie 3 punktów w szyku prostokątnym); środek obrotu przyciąga się do punktów siatki, wierzchołków, środków okręgów i krawędzi. Po wskazaniu poprzedni stan siatki wraca.
- **Dopasowanie / Wyrównanie**: okno powiększa się po włączeniu „Połóż na płaszczyźnie”, wybór płaszczyzny XY / XZ / YZ nie jest już przykryty.
- **Szkic - poziom / pion / 45°**: linia konstrukcyjna, wymiar szkicu oraz pierwszy odcinek łuku 3-punktowego i fasolki prostują się tak samo jak zwykła linia (czerwony podgląd).
- **Przybornik (Ulubione)**: dodane brakujące „Szkic na powierzchni” i „Szkic na narożniku”; Przybornik sam oferuje każde narzędzie z zakładek, więc nowe narzędzia będą się tam pojawiać automatycznie.

### 0.5.6 — płaszczyzny w Dopasowaniu, podświetlanie, bez duplikatów rozmiaru

- **Dopasowanie / Wyrównanie na płaszczyznę**: przycisk „Połóż na płaszczyźnie” pozwala zamiast ściany drugiej bryły wskazać XY, XZ albo YZ - wybrana ściana przeskakuje na tę płaszczyznę (odległość 0 od powierzchni), bryła zostaje po swojej stronie płaszczyzny.
- **Pochylenie ścianki i Boolean**: płaska ściana / bryła pod kursorem podświetla się przed wyborem.
- **Zatwierdź zmianę**: usunięty komunikat po każdej zmianie w historii; przycisk wygląda i reaguje jak „Pokaż wygaszone”, a w czasie przeliczania jest czerwony, potem wraca do normalnego wyglądu.
- **Zmiana rozmiaru bryły bez duplikatów w historii**: kolejne pociągnięcie tej samej ściany (Wyciągnij - dodaj / wytnij) poprawia wcześniejszy krok (suma odległości) zamiast dodawać nowy.

### 0.5.5 — Zatwierdź zmianę, szybsza historia, ukryte obiekty w pliku

- **Przycisk „Zatwierdź zmianę” na pasku historii** (obok „Pokaż wygaszone”): po zmianie kroku w historii dalsze kroki czekają (jasnopomarańczowe), a przycisk świeci na pomarańczowo. Można zmienić kilka kroków po kolei; kliknięcie przycisku przelicza wszystko raz, dopasowuje dalsze kroki i wraca na koniec projektu. Cofnij działa także na zatwierdzenie.
- **Przeliczanie tylko tego, co się zmieniło**: krok leżący w innym miejscu bryły niż zmiana (np. prawdziwy gwint na przedniej ścianie, gdy zmieniasz otwór na górze) nie jest liczony od nowa - jego fragment bryły przechodzi do nowej bryły. W projekcie z gwintem M64 przeliczenie po zmianie otworu trwa ok. 2 razy krócej, a wynik jest identyczny.
- **Przesuwanie otworu z fazą albo zaokrągleniem brzegu**: faza przesuwa się razem z otworem (wcześniej znikała), a przesunięcie liczy się kilka razy szybciej (ok. 3 s zamiast 8-9 s w dużej bryle). Gdy faza / zaokrąglenie nachodziłoby na inny otwór, zostaje usunięte z bryły i z historii (jedno Cofnij przywraca).
- **Podświetlenie otworu w Przesuń / Obróć** pojawia się od razu po najechaniu (także na fazę albo zaokrąglenie brzegu) - wcześniej liczyło się kilka sekund.
- **Ukryte i zablokowane obiekty z listy Obiekty zapisują się w projekcie** - po otwarciu pliku są dalej ukryte / zablokowane.

### 0.5.4 — historia sprawdzona na projekcie użytkownika

- **Edycja wyciągnięcia z historii ze strzałką**: dwuklik w krok Wyciągnięcia otwiera narzędzie z pomarańczową strzałką na profilu z kroku - przeciągnięcie zmienia wysokość jak przy zwykłym wyciąganiu (wcześniej strzałki nie było).
- **Niższa / wyższa bryła**: otwór wycięty ze szkicu na górnej ścianie, napis wyciągnięty na górze i zaokrąglenie brzegu otworu idą za nową górą (wcześniej Wycięcie świeciło na czerwono, a zaokrąglenie znikało z historii).
- **Szkic na ścianie idzie za tą ścianą według swojego miejsca**, a nie początku płaszczyzny szkicu - otwór pod gwint obok wyciągniętego prostokąta nie przeskakuje już na inną ścianę.
- **Zmiana napisu po zmianie bryły**: edycja napisu otwiera się na jego obecnym miejscu, a nowy napis jest dalej wyciągnięty / wycięty.
- **Gwint idzie za otworem**: po zmianie średnicy albo położenia otworu gwint znajduje ten otwór (wcześniej „Nie znaleziono otworu”).
- **Przesunięty otwór po zmianie bryły**: krok Przesunięcie otworu odnajduje otwór także wtedy, gdy wcześniejsza zmiana przesunęła go (np. wyższa bryła).
- Zaokrąglenie nie jest usuwane z historii, gdy przyczyną jest błąd wcześniejszego kroku.
- Przeliczanie prawdziwego gwintu (zwoje) trwa kilka - kilkanaście sekund przy każdej zmianie wcześniejszych kroków; gwint kosmetyczny przelicza się od razu.

### 0.5.3 — Połącz / Rozłącz, rysunek i biblioteka z kilku brył

- **Nowe narzędzie Połącz (zakładka Edycja)**: okno z wyborem Połącz albo Rozłącz. Połącz - wskaż co najmniej dwie bryły (podświetlają się przed kliknięciem, prawy przycisk odznacza, można też klikać pozycje i grupy na liście Obiekty) i Zatwierdź. Bryły nie są scalane - widać miejsca styku - ale zaznaczają się, przesuwają, kolorują i tną inne bryły razem, jak jedna. Na liście Obiekty trafiają do jednej grupy „Połączenie”. Rozłącz - kliknij jedną połączoną bryłę (zaznacza się całe połączenie) i Zatwierdź: bryły wracają do swoich dawnych grup. Zamknij anuluje.
- **Rysunek techniczny z kilku brył**: przy włączonym Utwórz rysunek albo Rysunek automatyczny zaznacz bryły albo całą grupę na liście Obiekty (albo Shift + klik) - okno już się nie zamyka - i kliknij Zastosuj: rysunek obejmuje wszystkie, jak jedną bryłę.
- **Biblioteka - kilka obiektów w jednym pliku**: przy Wstaw z pola roboczego zaznacz kilka brył albo całą grupę na liście Obiekty (albo Shift + klik) i kliknij Zapisz w okienku Do biblioteki. Wstawiony później plik daje kilka osobnych, niepołączonych brył - tak jak zostały zapisane.

### 0.5.2 — Cofnij dla zmian historii, bez duplikatów i czerwonych kroków

- **Cofnij / Ponów działa na zmiany w historii**: po edycji kroku, usunięciu, wyłączeniu albo przestawieniu kroku strzałka Cofnij (Ctrl+Z) przywraca całą historię sprzed tej zmiany, a Ponów - wynik zmiany. Popsuty edycją projekt da się zawsze cofnąć.
- **Zmiana treści napisu w historii**: napis po zmianie (inna liczba liter) dalej jest wycięty / wyciągnięty - krok Wycięcia albo Wyciągnięcia z połączeniem nie świeci się już na czerwono.
- **Wyciągnięcie górnej ściany na początku historii**: otwory, wycięte i wyciągnięte napisy oraz zaokrąglenia zrobione później na tej ścianie idą za nią na nową wysokość (bez czerwonych kroków).
- **Zaokrąglenie, które przestaje pasować**: zamiast błędu zostają krawędzie, które nadal pasują; gdy nie pasuje żadna, krok znika z historii (z komunikatem). Przesunięcie otworu z zaokrąglonym brzegiem tak, że nachodzi na inny otwór, usuwa to zaokrąglenie z bryły i z historii - jedno Cofnij przywraca oba. Otwór z zaokrąglonym brzegiem przesuwa się teraz razem z zaokrągleniem (wcześniej dawał błąd).
- **Bez duplikatów w historii**: kolejne przesunięcie / obrót tej samej bryły albo otworu, skalowanie, kolor i zmiana nazwy tego samego obiektu poprawiają jego wcześniejszy krok (zostaje ostatnia korekta), także gdy w międzyczasie były inne operacje, które tego obiektu nie dotyczyły.

### 0.5.1 — edycja kroków blach i sklejki

- **Blachy**: dwuklik w krok Zamiany na blachę, Kołnierza, Zawinięcia albo Kołnierza na noski otwiera to samo narzędzie ze ścianą / krawędzią i wartościami z kroku (długość, kąt, promień, strona wymiaru, zawinięcie, ścianka). Zatwierdź zastępuje krok. Późniejsze kołnierze tej blachy zachowują nową wartość wcześniejszego kołnierza (wcześniej przeliczenie przywracało starą).
- **Sklejka**: dwuklik w krok Płyty (profile z kroku), Ścianki (krawędzie i wysokość), Półki / przegrody (obie ściany) i Połączeń (wybrane rodzaje połączeń każdego styku) otwiera narzędzie z wyborem z kroku.
- Zastąpiony krok zachowuje identyfikatory swoich obiektów (ścianki, kopie, części) - dalsze kroki, które się do nich odwołują (np. Połączenia po zmianie wysokości ścianek), przeliczają się bez błędu.

### 0.5.0 — historia: wszystkie kroki edytowane w swoich narzędziach

- **Gwint, Skalowanie, Dopasowanie / Wyrównanie, Ścianka i Półka / przegroda (sklejka)**: dwuklik w krok otwiera narzędzie z wyborem i wartościami z kroku (otwór / wałek z rozmiarem i długością gwintu, skala, obie ściany dopasowania, krawędzie ścianek, ściany półki). Zastosuj zastępuje krok.
- **Usunięcie i zmiana nazwy**: dwuklik w krok usunięcia pokazuje model sprzed kroku z zaznaczonymi usuniętymi obiektami - zaznacz inne i naciśnij Delete (krok zostaje zastąpiony), Esc anuluje. Dwuklik w zmianę nazwy otwiera pole nazwy na liście Obiekty - Enter zapisuje nową nazwę w tym kroku.
- **Szybsze przeliczanie historii**: wymiary brył liczone raz na kształt (przy przeliczaniu wielu kroków te same bryły były mierzone setki razy).
- Okno wymiarów pod Tab przechodzi między polami także wtedy, gdy okno programu chwilowo nie ma fokusu.

### 0.4.99 — otwieranie plików, edycja kroków w oryginalnych narzędziach

- **Dwuklik w plik projektu**: program uruchomiony z plikiem .rccadx (dwuklik w Eksploratorze, „Otwórz za pomocą”) otwiera ten projekt - wcześniej nie uruchamiał się wcale. Przy pierwszym uruchomieniu RCCAD sam kojarzy pliki .rccadx ze sobą (dla bieżącego użytkownika).
- **Zmiana wysokości wyciągnięcia nie psuje historii**: szkic narysowany na ścianie bryły zapamiętuje tę ścianę i po zmianie bryły idzie za nią - otwory, wycięcia i zaokrąglenia zrobione później dopasowują się do nowej wysokości (działa też dla szkiców ze starszych projektów).
- **Edycja kroku zawsze w oryginalnym narzędziu**: usunięto zastępcze okienka edycji historii. Dwuklik w krok otwiera okno narzędzia, którym krok powstał - teraz także Szyk, Lustro, Przetnij, Przeciągnięcie, Loft, Przesuń / Obróć (także otworu) z wartościami i wyborem z kroku; Gwint, Skalowanie, Dopasowanie, Tekst, blachy i sklejka otwierają swoje narzędzie do ponownego wskazania. Zastosuj zastępuje krok, Zamknij - bez zmian.
- Lustro bez kopii zostawia obiekt tym samym obiektem - dalsze kroki go znajdują.

### 0.4.98 — pochylenie ścianki, przyciąganie do siatki i kątów

- Nowe narzędzie **Pochylenie ścianki** w zakładce Edycja: kliknij płaską ścianę bryły, pociągnij jedną z czterech strzałek przy jej bokach - ten bok podnosi się albo opuszcza, przeciwległy zostaje, a reszta bryły rozciąga się do nowej płaszczyzny. Zielony podgląd na żywo, Zastosuj zapisuje, Zamknij - bez zmian.
- **Przyciąganie do siatki przy każdej gęstości** (także kratka 5 x 5 mm): kursor klei się dokładnie do narożników widocznej kratki i do środka każdej kratki. Uchwyty szkicu przy przeciąganiu też się przyciągają.
- **Linia prostuje się sama**: rysowana linia w pobliżu poziomu, pionu albo 45° ustawia się dokładnie pod tym kątem i robi się czerwona. To tylko pomoc jak przyciąganie - odsunięcie kursora pozwala narysować dowolny kąt.
- **Przesuń / Obróć**: otwór albo kieszeń pod kursorem podświetla się na pomarańczowo, zanim się ją kliknie.

### 0.4.97 — historia bez duplikatów

- **Zmiana zamiast nowego kroku**: zmiana rozmiaru szkicu (uchwyty, Tab, Wyrównaj rozmiar) oraz przesunięcie / obrót szkicu zapisują się w kroku, który ten szkic narysował. Historia nie dostaje nowego kroku ani duplikatu, a wyciągnięcia, wycięcia i zaokrąglenia zrobione z tego szkicu przeliczają się od razu (np. większy prostokąt - większa bryła z tymi samymi zaokrągleniami, przesunięty okrąg - otwór w nowym miejscu).
- **Mniejsze / większe zaokrąglenie**: w narzędziu Zaokrąglenie kliknięcie w istniejące zaokrąglenie albo fazę otwiera krok, który je zrobił, z jego krawędziami i wartością - Zastosuj poprawia ten krok.
- Kolejne przesunięcia tej samej bryły, kolejne kolorowania oraz zmiany nazwy tego samego obiektu łączą się w jeden krok.

### 0.4.96 — otwory, zaokrąglenia, tekst na wklęsłym zaokrągleniu

- **Przesuń / Obróć otwór albo kieszeń**: kliknięcie jednej ściany otworu (okrągłego, kwadratowego, wielokątnego) zaznacza cały otwór - wszystkie jego ściany - i przesuwa go / obraca w całości wewnątrz bryły. Podgląd pokazuje otwór w nowym miejscu na pomarańczowo. Ściany nie przechylają się już pojedynczo. Kliknięcie ściany zewnętrznej działa jak dotąd (cała bryła).
- **Zaokrąglenia przy wcześniejszych zaokrągleniach**: krawędź, która kończy się na zaokrągleniach o tym samym promieniu, nie dawała się zaokrąglić. Teraz program liczy wszystkie zaokrąglenia tej bryły od nowa razem (jeden krok historii „połączone”).
- **Faza krawędzi przy zaokrągleniach**: działa (ścięcie klinem wzdłuż krawędzi) zamiast komunikatu o błędzie.
- **Tekst na wklęsłym zaokrągleniu**: litery z otworem (e, o, a, d...) dawały „nie udało się utworzyć poprawnej geometrii” - wyciągnięcie i wycięcie napisu działa.
- **Wyrównaj rozmiar**: kształt pod kursorem podświetla się przed kliknięciem - niebiesko (wzorzec), zielono (pasuje), czerwono (inny kształt).

### 0.4.95 — szybsza i pewniejsza historia

- **Edycja kroku tym samym narzędziem**: dwuklik w krok historii cofa model do stanu sprzed kroku i otwiera narzędzie, którym krok powstał (Wyciągnięcie / Wycięcie, Obrót, Zaokrąglenie / faza, Skorupa, Boolean, Kolor), z wartościami i wyborem z tego kroku. Zastosuj zastępuje krok, Zamknij przywraca model bez zmian. Krok szkicu otwiera szkic z zaznaczonym kształtem - uchwyty i Tab zmieniają wymiary, wyjście ze szkicu zapisuje zmianę.
- Po edycji kroku przeliczają się tylko dalsze kroki, które dotyczą zmienionych obiektów; reszta jest przenoszona bez liczenia. Szkic narysowany na ścianie bryły idzie za tą ścianą (np. wyższa bryła - szkic na jej górze przesuwa się w górę), więc dalsze wyciągnięcia nie „rozjeżdżają się”.
- **Przeskok w historii bez czekania**: okno nie zatrzymuje się przy klikaniu kroków - brakujące siatki liczą się w tle, a siatki pozostałych kroków program przygotowuje sam, gdy nic się nie dzieje. Projekt otwiera się kilka razy szybciej.
- Szkice wygaszone po wyciągnięciu nie są przeliczane przy każdej zmianie bryły pod nimi (wcześniej nawet kilka sekund na krok przy wielu szkicach na walcu) - ich obraz liczy się dopiero, gdy się pokażą.
- Naprawiony błąd, przez który edycja kroku przerywała się przy napisie na powierzchni (walcu).
- Z paska historii usunięto przyciski Cofnij (edycję), Zmienne, Warianty i Porównaj razem z ich funkcjami. Autozapis otwiera się teraz z menu Plik → Otwórz autozapis. Starsze projekty ze zmiennymi otwierają się normalnie (wartości wpisane w kroki).

### 0.4.94 — wyrównaj rozmiar, grupy, Boolean na grupie

- **Szkic na wklęsłym zaokrągleniu**: wyciągnięcia i wycięcia idą w dobrą stronę (program brał wklęsłe zaokrąglenie za wypukły walec, bo źle odczytywał punkt na ścianie).
- Każdy osobno dodany **tekst** ma na liście Obiekty własną grupę (kolejne teksty o tej samej treści dostają „(2)”, „(3)”...).
- Każdy nowy **szyk** zapisuje się jako nowa grupa na liście Obiekty (oryginał razem z kopiami).
- **Boolean**: przy włączonym narzędziu kliknięcie grupy (albo obiektu) na liście Obiekty zaznacza wszystkie jej bryły na polu roboczym. Zastosuj z „Suma” łączy je w jedną bryłę, która na liście Obiekty jest jedną pozycją (już bez grupy).
- Nowe narzędzie **Wyrównaj rozmiar** w zakładce Szkic (obok „Szkic na narożniku”): kliknij szkic wzorcowy, potem kolejne takie same kształty - od razu przyjmują jego wymiary (środek zostaje w miejscu). Zastosuj zapisuje zmiany jako jeden krok historii, Zamknij je cofa. Działa tylko dla kształtów tego samego rodzaju.

### 0.4.93 — kolory brył

- Nowe narzędzie **Kolor** w zakładce Edycja. Okno ma 16 kolorów i „Własny kolor…” (dowolny z palety barw). Dopóki okno jest otwarte i kolor jest wybrany, każda kliknięta bryła od razu zmienia kolor; szyk „jako jeden element” koloruje się cały.
- Kolory trafiają do projektu dopiero po **Zapisz** (krok historii - można cofnąć) i zostają po zapisaniu i ponownym otwarciu projektu. Zamknięcie okna bez Zapisz przywraca poprzednie kolory i kończy kolorowanie.
- Pole **Domyślny**: kolor nowych brył i brył bez własnego koloru (16 kolorów, własny albo jasnoszary programu). Bryły pokolorowane ręcznie zachowują swój kolor.
- Kolor zostaje przy operacjach na bryle (wyciągnięcie, Boolean, zaokrąglenie, przesunięcie, lustro, szyk, cięcie).
- Import modelu albo szkicu z wieloma elementami (STEP, STL, BREP, DXF, SVG) trafia na liście Obiekty do jednego folderu z nazwą pliku zamiast osobno na głównej liście. Bryły dostają różne kolory z palety (przy więcej niż 16 kolory się powtarzają).

# RCCAD Desktop 0.4.92 — szkic na walcu tylko po jednej stronie, płynny przekrój

- Wyciągnięcie i wycięcie szkicu albo napisu na walcu powstaje tylko w miejscu szkicu. Wcześniej ten sam kształt pojawiał się także po przeciwnej stronie walca (lustrzanie odwrócony).
- Przyczyna: punkt, w którym zaczyna się szkic na walcu, był brany z siatki wyświetlania (płaskie trójkąty), więc leżał ok. 0,01 mm pod prawdziwą powierzchnią. Dokładne owijanie go odrzucało i program przechodził na stary przybliżony rzut, który przebijał walec na wylot. Teraz taki punkt jest dosuwany do powierzchni walca (albo płaskiej ściany), także w istniejących projektach.
- Liczenie na walcu trwa ułamek sekundy zamiast kilku–kilkudziesięciu sekund (napis 5 liter: 0,9 s zamiast 14 s; dwa kształty: 0,5 s zamiast 25 s).
- Przybliżony rzut (stożek, kula, krawędź łukowa) również nie dokłada już kształtu po drugiej stronie bryły.
- Widok przekroju: zakreskowany materiał przesuwa się razem z płaszczyzną podczas przeciągania strzałki w głąb bryły, zamiast znikać do chwili zatrzymania. W trakcie ruchu widać ostatni policzony przekrój, a dokładny zastępuje go na bieżąco.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.91 — dokładne szkice na walcu i narożnikach

- Szkic na powierzchni i na narożniku jest owijany na bryle bez rozciągania (rozwinięcie pasa ścian): na walcu, ściance otworu, ostrym narożniku wypukłym i wklęsłym, zaokrągleniu wypukłym i wklęsłym oraz na krawędzi poziomej (wcześniej rozciągało ją o ok. 40%). Wyciągnięty kształt ma dokładnie wymiary szkicu mierzone po powierzchni, boki prostopadłe do powierzchni i stałą grubość.
- W ostrym narożniku dodana albo wycięta warstwa jest zamknięta na ostro (klin w narożniku), na zaokrągleniu biegnie łukiem. Szeroki szkic przechodzi przez zaokrąglenie na obie ściany i przez kolejne równoległe krawędzie.
- Litery z otworami (O, A, R, B…) na walcu i w narożnikach wyciągają się i wycinają poprawnie.
- Wyciąganie i wycinanie na powierzchni trwa ułamek sekundy także na bryłach z wieloma ścianami. Usunięte odsuwanie całej bryły, które potrafiło zawiesić program.
- Najechany szkic na powierzchni świeci się na niebiesko (wypełnienie uniesione nad powierzchnię, z otworami liter) - przed kliknięciem i także po wybraniu pierwszego profilu. Szkic na wklęsłej powierzchni nie chowa się już pod bryłą.
- Za duża wysokość na zaokrągleniu daje komunikat z jego promieniem.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.90 — poprawione wyciąganie na narożnikach i przyciąganie szyku

- Szkic na ostrym narożniku rysuje linie po powierzchni ścian. Punkty na granicy ściany nie przeskakują na dalszą ścianę bryły.
- Dodawanie i wycinanie okręgów oraz prostokątów działa na złożonych narożnikach skrzynki. Program tworzy narzędzie z miejscowych ścian zamiast próbować pogrubić całą bryłę. Wycinanie przez dwie sąsiednie ściany zachowuje poprawną bryłę.
- W trzypunktowym zakresie prostokątnego szyku szkiców klikane punkty przyciągają się do siatki, krawędzi i narożników brył oraz środków okręgów. Znacznik pokazuje wybrany punkt.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.89 — szkic dopasowany do bryły i szyk z trzech punktów

- Dwa przyciski szkicu na powierzchni i narożniku mają różne ikony i stoją tuż za „Nowy szkic”; „Inna powierzchnia” jest na końcu zakładki. Zmiana powierzchni zachowuje wybrany rodzaj szkicu.
- Pod kursorem widać punkt na walcu albo podświetloną krawędź narożnika. Gotowy szkic wskazuje się na jego widocznym obrysie, bez podświetlania całej ściany.
- Szkic jest rzutowany na najbliższą właściwą stronę bryły. Szerokość na walcu i pionowych narożnikach odpowiada odległości po powierzchni; wyciągnięcia zachowują ostre narożniki. Zbyt szeroki obrys zgłasza błąd zamiast pozostawać wewnątrz bryły. Podgląd kosztownej operacji jest uruchamiany rzadziej podczas przeciągania.
- „Zakres szkiców z 3 punktów” działa wyłącznie dla szyku prostokątnego szkiców. Pierwszym punktem jest środek szkicu; siatka pojawia się automatycznie na tej samej płaszczyźnie, a dwa kolejne punkty wskazuje się na niej. Usunięto przyczynę błędu `numpy.ndarray ... geomType`.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.88 — szkic na powierzchni bryły

- W zakładce **Szkic** są nowe narzędzia „Szkic na powierzchni” i „Szkic na narożniku”. Wskaż walec, ostrą krawędź albo wypukłe lub wklęsłe zaokrąglenie i narysuj zamknięty kształt lub tekst.
- Obrys szkicu jest wyświetlany na powierzchni bryły. Wyciągnięcie dopasowuje grubość do bryły i może dodawać albo wycinać materiał na powierzchni walcowej, ostrym narożniku oraz wypukłym i wklęsłym zaokrągleniu.
- Tekst zachowuje otwory liter. Szkic i operacja pozostają zapisane w projekcie i historii; po przesunięciu szkicu lub zmianie bryły obrys jest ponownie dopasowywany do powierzchni.
- Testy geometrii sprawdzają dodawanie i wycinanie na pięciu typach powierzchni, w tym wklęsłym zaokrągleniu.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.86 — zakres szyku punktami i uchwytami na ścieżce

- W prostokątnym szyku opcja „Zakres kopii z 3 punktów” pozwala wskazać płaszczyznę, po czym pierwszy punkt powstaje w rzucie środka wybranego obiektu. Dwa kliknięcia wyznaczają środki ostatnich kopii w obu kierunkach. Liczba kopii pozostaje edytowalna; odstępy są liczone dokładnie z końców zakresu. Dwie strzałki pozwalają później przesuwać te końce.
- W szyku wzdłuż linii dwie strzałki na ścieżce sterują początkiem i końcem rozmieszczenia. Gdy początek się przesuwa, oryginał i kopie zachowują poprawne położenie także po zapisaniu kroku historii.
- Podczas przeciągania szyku podgląd aktualizuje dane istniejących obiektów OpenGL, zamiast za każdym razem tworzyć je od nowa. Uchwyty odpowiadają od razu, a podgląd odświeża się co 16 ms, jeśli komputer nadąża z rysowaniem.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.85 — płynniejszy szyk brył i szkiców

- Przeciąganie strzałki szyku od razu przesuwa uchwyt i ustawia odstęp z dokładnością 0,01 mm.
- Podgląd przekształca wierzchołki wszystkich kopii zbiorczo. Przy dużych szykach brył pomija rysowanie kosztownych krawędzi podglądu; gotowe bryły zachowują krawędzie.
- Gotowe kopie szyku korzystają z przekształconej siatki źródłowej, więc utworzenie wielu kopii nie wymaga ponownej triangulacji każdej bryły.
- Co najmniej 24 widoczne kopie z tej samej grupy lub folderu są rysowane wspólnie. Każda nadal zachowuje własną bryłę CAD do wskazywania i edycji; zaznaczone kopie oraz przekrój są wyświetlane prawidłowo.
- Spóźniony wynik przygotowania przekroju po zamknięciu okna nie wywołuje już błędu.
- W lokalnym teście OpenGL 400 walców i 20 obrotów widoku zajęło 2,42 s zamiast 6,69 s. Obrazy obu metod były identyczne piksel w piksel; wynik zależy od komputera i sterownika.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.84 — przekrój materiału i wybieranie dużych szyków

- Wypełnienie i ukośne kreskowanie przekroju są zwykłymi obiektami sceny. Ich przygotowanie nie wymaga odczytów stanu bufora szablonu ani dodatkowego przejścia renderowania. Kontury powstają w tle; otwory i komory pozostają puste.
- Na wypełnionej powierzchni przekroju można wskazać płaszczyznę odniesienia do szkicu. Odsłonięte rzeczywiste ściany nadal można wybierać i obrabiać. Sam przekrój nie zmienia bryły ani eksportu.
- Wybór profilu szkicu na bryle omija zbędne wycinanie wszystkich obrysów z całej ściany. Profile dużych szyków są przygotowywane w tle, a ponowny wybór korzysta z pamięci podręcznej.
- Kliknięcie podczas przygotowywania szyku zapamiętuje miejsce na modelu i nie blokuje obracania widoku. Po przygotowaniu wybierana jest wskazana grupa.
- Budowa dokładnych narzędzi wyciągania oraz zbiorcze wycinanie odbywają się w tym samym procesie obliczeniowym. Usuwanie wykorzystanych szkiców i zapis powiązań historii nie przeszukują ponownie wszystkich par profili.
- Strzałka podąża także za wyborem innego profilu w już zaznaczonym szyku.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.83 — szyki szkiców, pełny przekrój i uchwyty wyboru

- Spóźniony wynik podświetlania profili nie przywraca usuniętego ani zmienionego zaznaczenia.
- Szkice w dużych szykach są rysowane zbiorczo, razem ze znacznikami środków. Podświetlenie i wskazywanie pozostają osobne; przesuwany szkic odłącza się od zbiorczego rysowania.
- Podgląd liniowego wyciągania/wycinania korzysta z zapamiętanej triangulacji profili, zamiast przy każdej zmianie odległości budować i sprawdzać setki brył CAD. Zatwierdzanie operacji nadal używa dokładnej geometrii OpenCascade.
- Rozłączne kontury i obszary nieprzecinające granic ściany omijają zbędne dzielenie Boolean. Nakładające się i zagnieżdżone kontury nadal przechodzą pełne dzielenie.
- Pełne różowe powierzchnie przekroju z ukośnym kreskowaniem także wtedy, gdy bufor szablonu OpenGL jest niedostępny. Kontury materiału powstają w tle z siatki widoku, bez przecinania bryły CAD; zapamiętana siatka pozostaje w procesie obliczeniowym.
- Otwory i komory pozostają puste. Można szkicować i wykonywać operacje na odsłoniętych oryginalnych ścianach wewnętrznych. Przekrój nie zmienia eksportowanej geometrii.
- Strzałki wyciągania, zaokrąglania/fazowania, grubości skorupy, gwintowania, przesuwania, skalowania i ścianek sklejki są umieszczane przy ostatnim wyborze. Odznaczenie ostatniego profilu/krawędzi/narożnika przywraca uchwyt przy poprzednim wyborze.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.81 — płynniejsze wskazywanie i przekrój

- Pamięć danych wskazywania oraz siatek usuwa pojedyncze najstarsze wpisy według limitu danych, zamiast kasować całość po 256 modelach.
- Indeksy przestrzenne wybierają kandydatów pod kursorem i na drodze promienia. Dotyczy to brył, szkiców, krawędzi i wierzchołków, również przy przekroju i podglądzie przesunięcia/obrotu.
- Macierz kamery, rzutowanie krawędzi i wierzchołków pozostają w pamięci do zmiany widoku lub modelu.
- Powiązanie trójkątów ze ścianami CAD i pamięć dokładnych obwiedni przyspieszają rozpoznawanie powierzchni. Wskazanie jest nadal sprawdzane na dokładnej geometrii.
- GPU przycina krawędzie przekroju bez przebudowy buforów podczas przesuwania. Renderowanie pomija obiekty poza kadrem.
- Proces operacji zachowuje wcześniej przesłane kształty; operacje Boolean przekazują tylko możliwych odbiorców. Brakująca lub usunięta z pamięci geometria jest przesyłana ponownie przed wykonaniem operacji.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.80 — pełny, kreskowany przekrój

- Przecięty materiał bryły ma nieprzezroczyste wypełnienie z ukośnym kreskowaniem, aktualizowane podczas przesuwania płaszczyzny przekroju.
- Otwory, kanały i komory pozostają puste; kreskowanie obejmuje wyłącznie materiał. Sąsiednie bryły mają naprzemienny kierunek kreskowania.
- Pełne wypełnienie blokuje wskazywanie zasłoniętych ścian i punktów. Przez rzeczywiste otwory nadal można wskazywać wnętrze.
- Przekrój pozostaje ustawieniem widoku i nie zmienia geometrii ani eksportu modelu.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.79 — czytelne pomiary i tryb pracy w przekroju

## Zmiany 0.4.79

- Wszystkie cztery panele Pomiarów są szersze, dopasowują wysokość do zawijanego tekstu, a długie wyniki przewijają się nad stale widocznymi przyciskami. Wielokrotne wskazywanie nie powiększa etykiet, a krótszy wynik zmniejsza panel.
- Prawy przycisk cofa jedno wskazanie w Odległości i Kącie: można poprawić drugi/trzeci punkt albo drugą krawędź/ścianę, zachowując wcześniejsze wybory. W Promieniu i Właściwościach czyści bieżący wynik.
- Widok przekroju: PRACUJ ukrywa strzałkę i blokuje ustawienia przekroju; PRZERWIJ przywraca strzałkę i wybór innej ściany.
- Wyłącz czyści płaszczyznę, odległość i tryb pracy; następne włączenie wymaga nowego wskazania ściany. Niezastosowane narzędzie/podgląd jest anulowane, a spóźniony wynik obliczeń nie trafia do modelu. Zatwierdzone zmiany pozostają zapisane.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.78 — Widok przekroju i dokładniejsze wskazywanie w pomiarach

## Zmiany 0.4.78

- Pasek przycisków widoku dopasowuje się do szerokości okna; przy węższych oknach kompaktowy rząd przechodzi pod zakładki, bez ich zasłaniania.
- **Widok przekroju** obok Skalowania w prawym górnym rogu. Wybierz płaską ścianę bryły (delikatne podświetlenie tylko tej ściany), przeciągnij pomarańczową strzałkę albo wpisz głębokość. Można odwrócić stronę przekroju, wybrać inną ścianę i wyłączyć podgląd.
- Przekrój pozostaje aktywny przy innych narzędziach. Wskazywanie ścian, krawędzi i punktów pomija odciętą część modelu, umożliwiając operacje na oryginalnych powierzchniach wewnętrznych. Nie zmienia kolorów całej bryły, dokumentu ani eksportowanej geometrii.
- **Pomiary:** przyciąganie do wierzchołków, środków i punktów krawędzi oraz powierzchni. Wskazany element ma podświetlenie, znacznik i nazwę; wybrane punkty/elementy są numerowane. Punkty krawędzi i powierzchni są rzutowane na dokładną geometrię CAD. Odległość pokazuje linię do punktu pod kursorem.
- **Kąt:** trzy punkty (drugi jest wierzchołkiem), dwie proste krawędzie albo dwie płaskie ściany. Podświetlenie wybranych elementów, łuk kąta oraz wynik z dopełnieniem do 180°. Przy krawędziach i ścianach podawany jest mniejszy i większy kąt między kierunkami.

Rozpakuj cały ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.75 — wybór ścianek i łączenie wyciągnięć

## Zmiany 0.4.75

- **Sklejka → Ścianka:** prawy przycisk na wstawionej ściance cofa tylko jej wstawienie, również ze wspólnego kroku kilku ścianek. Pozostałe narożniki przeliczają się, a narzędzie pozostaje otwarte. Operacje zależne od usuwanej ścianki trzeba najpierw cofnąć.
- **Sklejka → Półka/przegroda:** prawy przycisk odznacza wskazaną powierzchnię podpierającą; można wybrać inną bez zamykania panelu.
- **Wyciągnięcie → Do elementu → Połącz:** wybór bryły Początkowej albo Docelowej. Wyciągnięcie jest dodawane tylko do wybranej bryły, bez powielania materiału w drugiej. Wybór zapisuje się w historii projektu.
- **Boolean:** Zastosuj pozostawia panel otwarty i wynik jako bazę następnej operacji. Zamknij lub zmiana narzędzia kończy pracę.

Rozpakuj cały plik ZIP i uruchom `RCCAD Desktop/RCCAD Desktop.exe`.

## Wcześniejsze poprawki

# RCCAD Desktop 0.4.74 — kompletna poprawka gięć i ścianek na noski

## Poprawki 0.4.74

- Wszystkie poprawki zachowania otworów, kolejności gięcia i zbiorczego eksportu z 0.4.73, opisane poniżej.
- **Stała kolejność części przy przebudowie z interfejsu.** Dodanie kołnierza albo zastosowanie Reguł blach do później dodanej ścianki zachowuje kolejność części z dokumentu. Wybrana ścianka nie trafia już na początek listy przed podstawę i wcześniejsze ścianki.
- Dodatkowy test sprawdza kolejność zarówno przy dodawaniu gięcia, jak i zmianie reguł. Model pozostaje bez zmian przy nieudanej operacji.

## Wcześniejsze wydanie RCCAD Desktop 0.4.73 — zachowanie edycji i pełne rozwinięcia zespołów blachy

## Poprawki 0.4.73

- **Otwory i cięcia w ściankach na noski pozostają po dodaniu gięcia.** Program przechowuje automatyczne połączenia oddzielnie od edycji użytkownika. Dane połączeń zapisują się w projekcie i przenoszą razem z blachą przy przesuwaniu, obracaniu, jednakowym skalowaniu i wstawianiu z biblioteki.
- **Gięcie podstawy po otworach, gięciach i zawinięciach ścianek.** Zespół przelicza się z zapisanych parametrów, zachowując własne kołnierze ścianek, nazwy, położenia i edycje. Nowe gniazda powstają na płaskich częściach; końce sąsiednich łuków są docinane wzdłuż osi gięcia, zamiast ścinania ich krzywizny.
- **Kołnierze 135° na ściankach oraz wielopoziomowe wywinięcia.** Dopasowanie połączeń uwzględnia rzeczywiste płaskie części każdej zgiętej ścianki, co pozwala rozłożyć i ponownie złożyć sprawdzane skrzynki. Kontrola przenikania oraz odrzucanie rzeczywistych kolizji pozostają aktywne.
- **Kompletny zbiorczy DXF.** Błąd rozwinięcia dowolnej ścianki przerywa eksport z komunikatem; program nie zapisuje samej podstawy i nie nadpisuje poprzedniego pliku. Dodatkowe części są sprawdzane pod kątem jednakowej grubości.
- **Wszystkie linie gięcia w DXF i na rysunku.** Linie z kołnierzy ścianek trafiają do BEND_UP/BEND_DOWN w położeniu odpowiadającym ich konturom CUT, z kierunkiem i parametrami gięcia. Eksport działa ze złożonego i rozłożonego zespołu.
- **Starsze zapisane projekty:** przy operacji odtwarzany jest automatyczny wzorzec połączeń, aby odróżnić go od istniejących otworów i wycięć. Przebudowa nie odtwarza otworów, które zostały już utracone i zapisane w poprzedniej wersji — taki stan trzeba cofnąć do wcześniejszego kroku historii.
- Dodane testy regresji dla zachowania otworów, kolejności operacji, narożników, starszych projektów, rozłożenia / zgięcia i kompletności eksportu. Autotest gotowego EXE sprawdza także zespół blachy ze ścianką na noski oraz zachowanie otworu po kolejnych gięciach.

## Wcześniejsze wydanie RCCAD Desktop 0.4.72 — blacha gięta ze ściankami na noski w dowolnej kolejności

## Zmiany 0.4.72

- **Gięcie po ściankach na noski** (komunikat „Nie można dokładnie przenieść zmiany przy zakończeniu lub narożniku gięcia”): gniazda ścianek przy narożniku wpadały w łuk nowego gięcia. Teraz po dodaniu gięcia albo zawinięcia blacha liczy się bez gniazd, a jej ścianki na noski od nowa z zapamiętanych ustawień (te same nazwy, kolejność, zasady narożników) - dochodzą do nowego kołnierza i łączą się z nim noskami. Działa także po rozłożeniu i zgięciu oraz po skalowaniu.
- **Narożnik ścianki na noski i kołnierza giętego**: ścianka łączy się noskami nie tylko z płytą, na której stoi, ale z każdą płaską częścią blachy, której dotyka (ramiona sąsiednich kołnierzy giętych); dochodzi do kołnierza (łuk gięcia wycina docięcie), gniazda tylko w płaskich częściach - blacha dalej się rozkłada.
- **Zawinięcie na ściance na noski**: płyta ścianki opisana bez nosków (wcześniej długie docięcia przy końcach trafiały w zawinięcie i rozłożenie się nie udawało); noski przy narożniku zawinięcia są dozwolone, o ile nie wchodzą w łuk.
- **Wywinięcia na ściankach**: docinane także do kołnierzy giętych blachy - po dodaniu gięcia nic nie nachodzi.
- **Kołnierz na ściance na noski** (górą i bokiem): układ płyty ścianki zawsze od płyty, z której wychodzi - wcześniej kołnierz na górnej krawędzi ścianki kończył się komunikatem „Operacja rozdzieliłaby blachę”, a kołnierz na bocznej krawędzi przesuwał noski w bok.
- **Otwory i wycięcia po dodaniu kołnierza**: kołnierz mierzony zewnętrznie przy krawędzi od strony początku płyty skraca ją od tej strony - wcześniejsze otwory i wycięcia przesuwały się o promień + grubość; teraz zostają w miejscu (dotyczy każdej blachy).
- **Nosek w narożniku kołnierza**: nosek dotykający rogiem sąsiedniego ramienia należy do płyty, przy której leży - rozkładanie / zginanie się udaje.
- Sprawdzone warianty: gięcia + ścianki, ścianki + gięcie, zawinięcia na kołnierzach i na ściankach, ścianki na ściankach, kolejne gięcia - bez nachodzenia, z rozkładaniem i zgięciem w to samo miejsce.

## RCCAD Desktop 0.4.71 — zaznaczanie bez Shift w zaokrąglaniu, fazowaniu i wyciąganiu

## Zmiany 0.4.71

- **Zaokrąglanie i fazowanie**: każde kliknięcie dodaje kolejną krawędź albo narożnik (bez Shift, także na innych bryłach); Shift + klik odznacza pomyłkowo wybraną krawędź albo narożnik; kliknięcie obok bryły nie kasuje wyboru; dwuklik w ścianę dodaje jej obwód. Zastosuj (Enter) wykonuje operację na wszystkich naraz.
- **Wyciąganie**: każde kliknięcie dodaje kolejny profil, obszar albo ścianę (bez Shift) - ustawiona odległość zostaje; Shift + klik odznacza pomyłkowo wybrany.

## RCCAD Desktop 0.4.70 — wybór płyt do cięcia, strzałki skalowania

## Zmiany 0.4.70

- **Do cięcia - „Zaznaczone”**: płyta pod kursorem podświetla się przed kliknięciem, kliknięcie dodaje płytę (bez Shift), wybrane płyty są pomarańczowe, prawy przycisk odznacza.
- **Skalowanie - strzałki**: pomarańczowa strzałka w rogu obiektu przeciąga skalę jednakową, przy różnej skali w osiach - trzy strzałki w kolorach osi X, Y, Z. Pola X / Y / Z jedno pod drugim - widać je w całości.
- **Panele z przewijaniem**: treść zawsze na szerokość panelu - przy szerszych czcionkach (Windows) pola nie są już ucinane z prawej strony.

## RCCAD Desktop 0.4.69 — gięcia na ściankach na noski, narożniki nachodzących ścianek

## Zmiany 0.4.69

- **Gięcie i zawinięcie na ściance na noski**: ścianka na noski jest też blachą - na jej krawędziach działa zwykły Kołnierz i Zawinięcie (wcześniej tylko odwrotnie: ścianka na noski na giętym kołnierzu). Noski i docięcia ścianki są zachowywane jako zmiany płyty. Rozłóż blachę rozkłada także gięcia ścianki (jej rozwinięcie leży obok płyty, na której stoi), Zegnij przywraca wszystko dokładnie.
- **Narożniki nachodzących ścianek - Równolegle / Blacharskie** (Sklejka: Ścianka, Blacha: Kołnierz na noski): gdy nowa ścianka nachodzi na inną leżącą w tej samej płaszczyźnie (np. wywinięcia na górnych krawędziach sąsiednich ścianek skierowane w tę samą stronę - jak kołnierze przy gięciu), Równolegle: istniejąca przechodzi przez narożnik, nowa do niej dochodzi; Blacharskie: styk po przekątnej narożnika. Na styku od razu noski w płaszczyźnie płyt (zaznaczone jako połączone). Ścianki pod kątem do siebie: proste końce, noski jak w innych narożnikach. Sprawdzone dla sklejki i blachy, obie zasady, z rozkładaniem i składaniem - nic nie nachodzi na siebie.

## RCCAD Desktop 0.4.68 — skalowanie, wielokąty ścianka po ściance, grupa blachy

## Zmiany 0.4.68

- **Ścianki dodawane po jednej (Wstaw) w każdym wielokącie** (przesłany model - dziesięciokąt): przy dodaniu ścianki przeliczana była tylko sąsiednia ścianka, a jej drugi koniec tracił skos (zwłaszcza „Przy boku”) - ścianki były docięte prosto i Połączenia łączyły je tylko z podstawą. Teraz przeliczane są wszystkie ścianki podstawy bez połączeń: każdy narożnik schodzi się na skos i dostaje noski, przy dowolnej liczbie boków (sprawdzone 3-12, oba ustawienia, laser / frezarka / druk). Ścianki już docięte prosto trzeba dodać ponownie - komunikat przy Połączeniach to podpowiada.
- **Skalowanie** (nowy przycisk w prawym górnym rogu, obok płaszczyzn): zmiana rozmiaru zaznaczonych obiektów, szkiców albo całej grupy - skala w procentach, osobno w osiach X / Y / Z, punkt stały: środek, spód albo początek układu; wymiary przed i po, podgląd na żywo, Enter zatwierdza. Blacha (skala jednakowa) zachowuje gięcia i dalej się rozkłada, płyty dostają nową grubość, szkic skaluje się z płaszczyzną.
- **Blacha ze ściankami na noski - wspólna grupa na liście Obiekty**: folder z nazwą blachy, w nim blacha i każda ścianka osobno; kliknięcie dowolnej części na polu roboczym zaznacza całość do przesuwania, obracania, skalowania i innych operacji.

## RCCAD Desktop 0.4.67 — ścianki na noski razem z blachą, płyty od 0,1 mm

## Zmiany 0.4.67

- **Blacha ze ściankami na noski jak jedna blacha**: Rozłóż blachę rozkłada także ścianki na noski - każda kładzie się płasko obok płyty, na której stoi (noski naprzeciw gniazd), i jedzie razem z tą płytą do rozwinięcia; Zegnij blachę stawia je z powrotem dokładnie na miejsce. Kliknięcie ścianki też rozkłada / składa całą blachę.
- **Jeden element**: blacha i jej ścianki tworzą wspólną grupę - zaznaczają się razem, przesuwają i obracają razem, zapisują się razem do biblioteki; wstawiona kopia ma własne połączenia i dalej się rozkłada i składa (także po przesunięciu).
- **Rozwinięcie DXF i Rysunek blachy do gięcia**: ścianki na noski są w pliku / na rysunku obok rozwinięcia (warstwa CUT), widok izometryczny pokazuje całość złożoną.
- **Sklejka - Płyta**: grubość od 0,1 mm (wcześniej od 0,5 mm).

## RCCAD Desktop 0.4.66 — kołnierz na noski w Blasze, Wstaw w Ściance, grupy w przesuwaniu i wyciąganiu

## Zmiany 0.4.66

- **Kołnierz na noski (Blacha, obok Zawinięcia)**: zamiast gięcia na krawędzi powstaje płaska ścianka o grubości blachy, połączona z blachą noskami jak pudełka ze Sklejki; sąsiednie takie ścianki łączą się noskami także ze sobą. Długość i wymiar jak przy Kołnierzu - „Zewnętrzna” zachowuje wymiar zewnętrzny (blacha 100 × 60 + 30 mm = pudełko 100 × 60 × 30), „Wewnętrzna” - wewnętrzny. Szerokość noska, luz, druga strona. Przyciski jak w Kołnierzu: Wstaw czerwony - kliknięcie krawędzi od razu dodaje ściankę. Gniazda tylko w płaskiej części blachy - blacha dalej się rozkłada i zgina; ścianki są płytami (Do cięcia → DXF).
- **Ścianka (Sklejka) jak Kołnierz**: przycisk Wstaw - czerwony: każde kliknięcie krawędzi od razu dodaje ściankę (bez Zastosuj), zielony: tylko wybór. Ścianki dodawane po jednej schodzą się w narożnikach tak samo jak dodane naraz.
- **Cała grupa z listy Obiekty**: po zaznaczeniu grupy (albo kilku pozycji) Przesuń i Obróć przesuwają / obracają wszystkie jej elementy razem.
- **Wyciągnij zaznaczone szkice**: zaznaczone szkice (np. cała grupa importu DXF / SVG) są od razu wybrane do wyciągnięcia ze wszystkimi profilami; Shift + klik odznacza te, które nie mają być wyciągnięte.

## RCCAD Desktop 0.4.65 — ostre narożniki pudełek, ofset szkicu na ścianie, zwinięte grupy

## Zmiany 0.4.65

- **Ścianki w ostrych narożnikach (przesłany model)**: przy laserze i frezarce koniec ścianki cięty prostopadle przechodził przez zewnętrzny wierzchołek narożnika, więc przy kącie ostrym (w modelu 66°) wewnętrzny róg ścianki wystawał poza sąsiednią ściankę. Teraz koniec kończy się na zewnętrznej stronie sąsiedniej ścianki - nic nie wystaje, we wszystkich pudełkach tego typu.
- **Inne pudełka-wielokąty**: ostre trójkąty (noski przy podstawie już się nie gubią), wklęsły narożnik prosty przy ściankach „Przy boku” (ścianki nie nachodzą na siebie) i ścianki prawie w jednej linii (styk na skos zamiast rozjechanych wczepów). Fałszywe komunikaty o pominiętym połączeniu przy płytach, które się nie stykają, zniknęły. Sprawdzone na kilkudziesięciu losowych wielokątach - wcześniej większość z nich miała wystające lub nachodzące ścianki.
- **Ofset szkicu na ścianie bryły**: szkicu narysowanego dokładnie po obrysie ściany nie dało się wybrać do ofsetu - kliknięcie trafiało w krawędź bryły leżącą w tym samym miejscu. Ofset wybiera teraz tylko linie szkiców.
- **Lista Obiekty**: nowa grupa (także pudełko ze Sklejki, import SVG / DXF) pojawia się zwinięta; strzałka ją rozwija.

## RCCAD Desktop 0.4.64 — rozłóż / złóż płyty, frez i narożniki gniazd przy frezowaniu

## Zmiany 0.4.64

- **Rozłóż płyty / Złóż płyty (zakładka Sklejka)**: jak w Blasze - całe pudełko albo mebel kładzie się płasko, płyta obok płyty, w miejscu pudełka, i wraca do złożenia. Płyty pamiętają oba położenia: można je przestawiać na rozkładzie pojedynczo (np. pod arkusz), przesuwać i obracać całość, zapisać do biblioteki i wstawić w dowolnym miejscu - nadal się składają i rozkładają. Pudełko składa się tam, gdzie leży jego podstawa. Tylko przesuwanie płyt (siatki przekształcane, bez przeliczania) - natychmiast, także przy dużych meblach.
- **Biblioteka**: kliknięcie płyty pudełka zapisuje całe pudełko (z pamięcią rozłożenia); każda wstawiona kopia składa się niezależnie.
- **Frezowanie - narożniki gniazd i nosków** (przesłany model FREZ): przy płycie 2 mm frez 6 mm robił „psie kości” większe niż gniazda - z połączeń zostawały bąble. W panelu Połączenia jest teraz wybór narożników: Psie kości, T-kości (wycięcie wzdłuż boku, mniej widoczne) albo Bez. Gdy frez jest szerszy niż gniazdo, pojawia się czerwone ostrzeżenie i przycisk „Dobierz frez Ø… mm” (największy typowy frez, który się mieści). Nacięcia krzyżowe nowych przegród używają tego samego frezu i narożników (wcześniej zawsze 6 mm).

## RCCAD Desktop 0.4.63 — operacje na wszystkich zaznaczonych, pominięte połączenia, eksport wielokątów

## Zmiany 0.4.63

- **Kilka zaznaczonych = operacja na wszystkich**: jak przy Przesuń / obróć - Lustro, Szyk, Przetnij bryłę i Skorupa działają na wszystkie bryły zaznaczone na liście Obiekty albo na polu roboczym, jednym krokiem historii. Zaznaczone świecą się na niebiesko, kroki pokazują „+ N zaznaczone”. Lustro: ta sama płaszczyzna dla wszystkich; Przetnij płaszczyzną: każda przez swój środek; Skorupa: ta sama grubość i otwarta ściana zwrócona w tę samą stronę.
- **Noski przy wklęsłej podstawie (przesłany model)**: przy podstawie-wielokącie z wklęsłym narożnikiem ścianki po obu stronach tego narożnika nie były wykrywane jako stykające się z podstawą (podstawa wystaje tam po obu stronach płaszczyzny ścianki) - dlatego nie dostawały nosków. Teraz każda ścianka łączy się z podstawą, w trybie Na podstawie i Przy boku, dla lasera, frezarki i druku.
- **Połączenia (Sklejka)**: styk, na którym połączenia nie da się wykonać, nie psuje już pozostałych - jest pomijany, reszta płyt dostaje noski, a pozycja na liście ma czerwoną ramkę z przyczyną (także komunikat po zatwierdzeniu). Program wykrywa też noski, które nie zmieściły się na końcu płyty albo odstają od niej.
- **Do cięcia**: eksport DXF pudełek z podstawą-wielokątem przy laserze (kompensacja szerokości cięcia) już nie kończy się błędem; przy błędzie komunikat podaje nazwę płyty.

## RCCAD Desktop 0.4.62 — akcje na zaznaczonych obiektach, przegrody na krzyż, ukryte płyty

## Zmiany 0.4.62

- **Okno Obiekty**: oko (ukryj / pokaż), kłódka, kosz oraz „Do grupy”, „Nowa grupa”, „Wyjmij z grupy” na pozycji, która jest zaznaczona, działają na wszystkie zaznaczone pozycje naraz. Na pozycji niezaznaczonej - tylko na nią.
- **Przegrody na krzyż (Sklejka)**: półka / przegroda dodana tak, że przechodzi na wylot przez istniejącą prostopadłą przegrodę, od razu dostaje z nią nacięcia krzyżowe do połowy (obie płyty, z luzem i „psimi kośćmi” przy frezarce). Półka kończąca się w ściance nie jest krzyżem - tylko się z nią styka.
- **Ukryte płyty**: płyty ukryte na liście obiektów (przekreślone oko) są dla nowych półek, przegród i ścianek niewidoczne - nowe dodają się tak, jakby ich nie było. Pomijają je też Połączenia.

## RCCAD Desktop 0.4.61 — wczepy laserowe w wielokątach, szybki import SVG/DXF, Shift w zaokrąglaniu

## Zmiany 0.4.61

- **Wczepy pod laser w narożnikach wielokąta** (wg przykładowego modelu): przy laserze i frezarce końce ścianek są cięte prostopadle do płyty; na przemian jedna ścianka dochodzi do zewnętrznego wierzchołka narożnika, a druga jest w tym pasie cofnięta (z luzem). Żadnych skosów - każdą płytę da się wyciąć laserem. Druk 3D zostaje przy wczepach na skos. „Bez połączenia” przy laserze: jedna ścianka zachodzi na drugą na całej wysokości.
- **Połączenia w tle**: wykrywanie styków i podgląd połączeń liczy osobny proces (inny rdzeń procesora), siatki przychodzą gotowe - wpisywanie ustawień w panelu nie zwalnia.
- **Zaokrąglanie i fazowanie**: Shift + klik dodaje kolejne krawędzie i narożniki - także razem i na kilku bryłach naraz; całość jednym krokiem historii.
- **Import SVG / DXF**: krzywe Béziera, łuki, przekształcenia (transform) i jednostki - koniec ze zniekształceniami; długość bez jednostki to piksele (96 na cal), więc rysunki nie są już za duże. Kontury łączone w obwody, wiele konturów trafia do jednej grupy na liście obiektów. DXF z jednostkami z nagłówka.
- **Szybkość przy złożonych szkicach**: obszary szkicu liczą się wielokrotnie szybciej (np. 400 krzywych: z ok. 45 s do ok. 1 s), widok nie przelicza zakresu sceny przy każdym punkcie, krawędzie krzywych próbkowane szybciej.

## RCCAD Desktop 0.4.60 — pudełka z wielokąta, wczepy na skos, rysunek płyt

## Zmiany 0.4.60

- **Ścianki na wielokącie**: na podstawie-wielokącie ścianki (na podstawie i przy boku) schodzą się w narożnikach na skos - nie nachodzą na siebie i nie zostawiają szczelin. Przy boku narożniki prostokąta są teraz pełne.
- **Wczepy w narożnikach pod kątem**: ścianki stykające się tylko skośnymi końcami można połączyć noskami (nowy rodzaj styku „Narożnik pod kątem”).
- **Rysunek płyt** (zakładka Rysunek): kliknij płytę pudełka - wszystkie płyty z jego grupy rozłożone płasko obok siebie, każda z nazwą i wymiarami, a obok widok izometryczny całości.
- **Do cięcia**: przełącznik „Wszystkie płyty / Zaznaczone” - domyślnie zapisuje wszystkie płyty.
- **Grupa pudełka**: podstawa i ścianki trafiają do jednej grupy na liście obiektów (Pudełko 1, 2…), półki do grupy ścian, między którymi stoją.
- Noski przy ściankach przyciętych na skos nie wychodzą poza koniec ścianki ani nie wchodzą w sąsiednią płytę.

## RCCAD Desktop 0.4.59 — nowa zakładka Sklejka

## Zmiany 0.4.59

- **Zakładka Sklejka** - meble i pudełka ze sklejki: regały, szafki, pudełka. Pięć narzędzi: Płyta, Ścianka, Półka / przegroda, Połączenia, Do cięcia.
- **Metoda produkcji**: cięcie laserowe, frezowanie CNC albo druk 3D, z grubością płyty zapamiętywaną osobno dla każdej metody. Metoda decyduje, jakie połączenia da się wykonać (laser tylko na wylot).
- **Płyta**: dowolny zamknięty profil szkicu (łuki, wycięcia) albo płaska ściana → płyta o grubości sklejki, nad albo pod szkicem; Shift - kilka naraz.
- **Ścianka**: płyta na prostej krawędzi płyty, jak przy blasze - na podstawie albo przy boku, po wybranej stronie; wysokość strzałką; Shift - kilka krawędzi naraz (dłuższe ścianki przez całą długość, krótsze między nimi).
- **Półka / przegroda**: płyta między dwiema ścianami naprzeciw siebie, pozioma albo pionowa, położenie strzałką albo kilka płyt rozłożonych równo; przycinana do wolnego miejsca między płytami.
- **Połączenia rozpoznawane automatycznie**: narożnik (L), płyta w płycie (T), krzyż (X). Do wyboru: wczepy, czopy i gniazda przelotowe, gniazda nieprzelotowe, rowek, nacięcia krzyżowe, bez połączenia. Niedostępne dla metody są wyszarzone, a po zmianie metody zamieniają się na możliwe. Szerokość noska (liczba nosków zawsze nieparzysta), luz pasowania, głębokość gniazd, „psie kości” na średnicę frezu przy CNC. Podgląd na płytach przed zatwierdzeniem, krok w historii.
- **Do cięcia**: lista płyt z wymiarami i zapis - DXF 1:1 mm (warstwy CUT, POCKET z głębokością, OPIS; przy laserze kompensacja szerokości cięcia) albo osobne pliki STL do druku, płyty położone płasko.

## RCCAD Desktop 0.4.58 — cięcie szkicem, strzałka skorupy, wierzchołek wielokąta w kursorze

## Zmiany 0.4.58

- **Przetnij bryłę szkicem**: szkic pod kursorem podświetla się na pomarańczowo (tak samo bryła do przecięcia, ściana i bryła tnąca) - widać, co zostanie wskazane.
- **Cięcie jedną linią**: pojedyncza prosta linia przecina bryłę (płaszczyzna cięcia z płaszczyzny szkicu); linia kończąca się na bryle jest przedłużana przez całą bryłę.
- **Skorupa - strzałka grubości**: pomarańczowa strzałka na wydrążanej bryle; przeciąganie pogrubia albo pocienia ścianki z podglądem na żywo.
- **Skorupa - panel**: opis nad przyciskami nie zasłania już wyboru Do wewnątrz / Na zewnątrz.
- **Wielokąt**: pierwszy wierzchołek jest zawsze w punkcie kursora, także przyciągniętym do kratki siatki, krawędzi lub wierzchołka - wielkość nie przeskakuje, a punkt idzie razem z wielkością; odległość od środka to wielkość, kierunek to obrót.

## RCCAD Desktop 0.4.57 — czysty gwint po imporcie, okienko liczby kątów

## Zmiany 0.4.57

- **Gwint po eksporcie i imporcie STEP**: długie krawędzie śrubowe (np. gwint 50 mm) rysowały się zbyt małą liczbą punktów - ich cięciwy przecinały bryłę i wyglądały jak mieszanka linii i siatki trójkątów (w otworze wyciętym wzdłuż gwintu, w sześcianie wyciętym kształtem gwintu). Teraz krawędzie są próbkowane wg ugięcia i leżą dokładnie na zwojach. Sama geometria była poprawna.
- **Linie gwintu nie zostają**: podgląd gwintu znika po wyjściu z narzędzia Gwint (Esc, inne narzędzie), po usunięciu albo ukryciu wskazanego walca i po wyczyszczeniu pola roboczego.
- **Liczba kątów wielokąta**: nowe okienko z grafiką wielokąta i polem do wpisania (3–64), bez strzałek pola liczbowego.
- **Strzałki przy kształtach**: ponowne kliknięcie strzałki przy wielokącie, prostokącie i okręgu chowa okienko (wcześniej zamykało się i od razu otwierało).

## RCCAD Desktop 0.4.56 — biblioteka z gwintami i blachą, więcej opcji gwintu

## Zmiany 0.4.56

- **Biblioteka zachowuje gwinty i blachę**: obiekt z gwintem wirtualnym wraca z biblioteki z tym samym gwintem (przeniesionym na nowe miejsce), a wygięta blacha dalej jest blachą - można ją rozłożyć i zgiąć.
- **Wielokąt**: wierzchołek przykleja się do punktu, do którego przyciągnął się kursor (kratka siatki, wierzchołek szkicu lub bryły); poza punktami - wielkość w poziomie, obrót w pionie jak dotąd.
- **Gwint - Shift**: kilka otworów / wałków naraz, jednym krokiem (każdy z dopasowanym rozmiarem przy automatycznym dopasowaniu).
- **Gwint - „Od razu prawdziwy gwint”** (domyślnie wyłączone): zwoje od razu w bryle.
- **Gwint - zamiana wirtualnego na prawdziwy**: po wskazaniu otworu z gwintem wirtualnym przycisk zamienia go na taki sam prawdziwy (w tle).
- **Wycięcie bryłą z gwintem** (np. śrubą) zostawia w wycinanej bryle gwint wewnętrzny tego samego rozmiaru na długości przejścia.

## RCCAD Desktop 0.4.55 — wymiary pod Tab, nowy wielokąt, prawdziwy gwint w eksporcie

## Zmiany 0.4.55

- **Okno wymiarów pod Tab w trakcie rysowania**: pola od razu z bieżącymi wymiarami kształtu, zaznaczone (wpisanie liczby je zastępuje); Tab przechodzi do kolejnego wymiaru, kształt zmienia się na bieżąco, Enter albo nowy przycisk Zatwierdź tworzy kształt.
- **Wielokąt**: po kliknięciu środka ruch w prawo / w lewo ustala wielkość, w górę / w dół obraca wielokąt na płaszczyźnie; Tab - promień i obrót. Liczba kątów ustawiana strzałką przy wielokącie na pasku kształtów (pole 3–64 i szybkie wybory).
- **Szkic po wyciągnięciu**: ukryty jak zwykły obiekt - przekreślone oko na liście Obiekty; kliknięcie oka go pokazuje.
- **Gwint niebieski** (linia śrubowa gwintu kosmetycznego).
- **Prawdziwy gwint w eksporcie STL / STEP**: w tle, w osobnym procesie, bryły z gwintami dostają w pliku prawdziwe zwoje (do druku 3D) - w tym czasie można normalnie pracować (eksport nie blokuje okna).

## RCCAD Desktop 0.4.54 — gwinty, podświetlanie i znacznik miejsca w Bibliotece

## Zmiany 0.4.54

- **Gwint (zakładka Edycja)**: wewnętrzny i zewnętrzny na otworze albo wałku; rodzaje M, M×P (drobnozwojny), UNC, UNF, G (BSPP), Tr; kierunek prawy / lewy; automatyczne dopasowanie rozmiaru do otworu albo - po wyłączeniu - dopasowanie otworu / wałka do wybranego gwintu; cała długość albo określona (długość, odsunięcie). Strzałki w widoku: końce zakresu z obu stron i rozmiar; podgląd i opis na żywo, gwint powstaje po Zastosuj.
- **Gwint bez spowalniania**: kosmetyczny - bryła dostaje tylko właściwą średnicę (szybka operacja na walcu), a zwoje to lekka linia śrubowa zapisana przy bryle (długie gwinty rysują się rzadziej). Gwint przesuwa się, obraca, kopiuje w szyku i odbija razem z bryłą; zapisuje się w projekcie i w historii (cofanie).
- **Biblioteka - Wstaw z pola roboczego**: obiekt pod kursorem podświetla się jak przy zaznaczeniu, dodaje się dopiero po kliknięciu.
- **Biblioteka - Wstaw na pole robocze**: znacznik pokazuje miejsce (Siatka - przyciągana do kratki, Ściana, Wierzchołek, Płaszczyzna). Obiekt staje przy ścianie od jej zewnętrznej strony, szkic kładzie się na ścianie / płaszczyźnie (obrócony do niej).

## RCCAD Desktop 0.4.53 — Biblioteka obiektów i szkiców

## Zmiany 0.4.53

- **Nowa zakładka Biblioteka**: Importuj (jak w menu Plik), Wstaw obiekt, Wstaw szkic.
- **Okno biblioteki** (osobne dla obiektów i szkiców): foldery i pliki z ikonami i plakietką formatu; Nowy folder z od razu wpisywaną nazwą, wchodzenie dwuklikiem, strzałka „cofnij o jeden folder” i domek „strona startowa”, zmiana nazw (F2), prawy przycisk - Kopiuj / Wytnij / Wklej / Usuń / Zmień nazwę / Nowy folder (także skróty klawiszowe).
- **Importuj** kopiuje pliki do bieżącego folderu bez zmiany formatu: obiekty STEP / STL / BREP, szkice DXF / SVG.
- **Wstaw z pola roboczego**: okno chowa się do czasu kliknięcia bryły / szkicu (prawy przycisk albo Esc anuluje); element zapisuje się w bieżącym folderze w formacie programu (szyk „jako jeden element” i napis w całości).
- **Wstaw na pole robocze** (też dwuklik na pliku): okno chowa się, element idzie za kursorem, kliknięcie stawia go na ścianie / płaszczyźnie / podłożu (obiekt spodem, szkic środkiem razem z płaszczyzną), potem okno wraca.
- **Eksportuj**: pliki z własnym formatem bez zmian, obiekty z pola roboczego jako STEP, szkice jako DXF; foldery z całą zawartością.
- Biblioteka to zwykłe foldery w „Ustawienia/Biblioteka” (Obiekty, Szkice) - przenosi się do nowej wersji razem z folderem Ustawienia.

## RCCAD Desktop 0.4.52 — strzałki odstępu w szyku

## Zmiany 0.4.52

- **Szyk prostokątny: strzałki X, Y, Z na obiekcie** (czerwona, zielona, niebieska; dla szkicu w układzie jego płaszczyzny). Koniec strzałki stoi na pierwszej kopii, przeciągnięcie zmienia odstęp w tym kierunku na żywo (wartość przy strzałce i w panelu). Przeciągnięcie przez zero przenosi kopie na drugą stronę, a przy ilości 1 dodaje kopię.
- Lista obiektów: wysokość okna uwzględnia podpowiedź na dole (przy krótkiej liście nie zachodzi już na wiersze).

## RCCAD Desktop 0.4.51 — grupy dla tekstu i nowych brył, nietykalne ukryte obiekty, eksport widocznych

## Zmiany 0.4.51

- **Tekst od razu jako grupa** na liście obiektów (Tekst „…”), zamiast osobnych liter. Cofnięte domyślne pogrubienie tekstu z 0.4.50.
- **Nowe bryły z jednej operacji w grupie**: wyciągnięcie (także obrót i przeciągnięcie) kilku profili naraz jako nowe bryły - napisu, szyku szkiców - od razu tworzy grupę „… — bryły”.
- **Okno Obiekty zwija się do paska**: strzałka ▸ w nagłówku chowa okno w cienki pasek przy prawej krawędzi, strzałka na środku paska je rozwija.
- **Ukryte obiekty są nietykalne**: wycięcie, połączenie, obrót, przeciągnięcie i wyciągnięcie złożone nie zmieniają brył ukrytych okiem na liście (zapisane w kroku, więc także przy przeliczaniu historii).
- **Eksport**: tylko obiekty widoczne na polu roboczym; gdy któreś z nich są zaznaczone - tylko zaznaczone.

## RCCAD Desktop 0.4.50 — nowa kostka nawigacji, grupy na liście obiektów, porządki w szkicach

## Zmiany 0.4.50

- **Kostka nawigacji**: nowy wygląd (fazowane krawędzie, cieniowanie, wyraźniejsze napisy, pierścień orientacji) i strzałki obrotu obrazu o 90° w płaszczyźnie ekranu (lewy / prawy górny róg). Przerzucanie trójkątami działa względem ekranu także po obróceniu obrazu; przesuwanie i obracanie myszą idą za kursorem.
- **„Góra do góry” przy wyborze płaszczyzny / ściany**: widok ustawia się prosto na płaszczyznę bez przekręcenia - na ścianach pionowych oś Z w górę, na poziomych napis GÓRA na kostce stoi prosto (wcześniej leżał na boku). Obrót można potem dopasować nowymi strzałkami.
- **Szyk na liście obiektów**: „Jeden element” to jedna pozycja (z liczbą ×N; oko, blokada i kosz działają na całość), „Osobno” tworzy grupę (folder) z oryginałem i kopiami.
- **Grupy na liście obiektów**: nowa grupa z zaznaczonych (przycisk z folderem), prawy przycisk na elemencie - przenieś do grupy / nowa grupa / wyjmij z grupy; grupy zwijane, z okiem i koszem dla całości, zmiana nazwy dwuklikiem, rozgrupowanie. Zmiany grup są krokami historii (cofanie / ponawianie) i zapisują się w pliku.
- **Nożyczki**: kawałki kilku kształtów, które po przycięciu tworzą jeden zamknięty obrys, stają się jednym szkicem.
- **Szkic wychodzący poza ścianę bryły**: część na ścianie i część poza nią to osobne obszary - każdą można wyciągnąć niezależnie (stare kroki historii przeliczają się bez zmian).

## RCCAD Desktop 0.4.49 — podglądy w tle, płynne przesuwanie i obracanie

## Zmiany 0.4.49

- **Przesuń / Obróć bez przeliczania**: do Zastosuj bryła tylko przesuwa się / obraca na ekranie; geometria liczy się w tle dopiero po zatwierdzeniu.
- **Bryłę łapie się tam, gdzie ją widać**: wcześniej po przesunięciu kliknięcie w widoczną bryłę trafiało w pustkę (program szukał jej w starym miejscu), więc nie dało się jej dalej przeciągać, a kliknięcie obok wybierało ją od nowa i kasowało ustawione wartości. Teraz wskazywanie uwzględnia przesunięcie / obrót z podglądu, a ponowne kliknięcie tego samego obiektu zostawia ustawienie.
- **Podglądy w procesach liczących**: wyciągnięcie, obrót, przeciągnięcie, wyciągnięcie złożone, skorupa, operacje logiczne, przecięcie, lustro, dopasowanie i zmiana kroku historii liczą się w osobnych procesach; okno nie czeka na wynik, a podgląd pokazuje się, gdy jest gotowy (zawsze dla ostatniej wartości).
- **Bez zbędnego liczenia przy zmianie wartości**: środek bryły, odstęp szkicu od skręconej ściany i położenie profilu względem brył (połącz / wytnij) liczą się raz dla zaznaczenia, a nie przy każdej zmianie liczby. Pomiar (blok z 64 zaokrągleniami): przesuwanie płaszczyzny cięcia - najdłuższe zacięcie 300 ms → 45 ms.

## RCCAD Desktop 0.4.48 — praca w tle bez zacinania, natychmiastowy podgląd zaokrągleń

## Zmiany 0.4.48

- **Operacje w osobnych procesach**: wyciągnięcie, obrót, przeciągnięcie, skorupa, zaokrąglenie / faza, operacje logiczne, przecinanie, lustro, szyk, przesuwanie / obracanie brył i przeliczanie kroków historii liczą procesy liczące; okno tylko czeka na wynik, więc w tym czasie można obracać, przybliżać i oglądać model.
- **Esc przerywa trwającą operację**: okno od razu wraca do pracy, model zostaje bez zmian (wynik liczony w tle jest pomijany).
- **Pasek pracy w tle pod kostką nawigacji**: mały pomarańczowy pasek przesuwa się, gdy coś się liczy (operacja, podgląd, dopracowanie siatek, przygotowanie rozwinięć) i znika, gdy wszystko gotowe.
- **Natychmiastowy podgląd zaokrąglenia / fazy**: na prostych krawędziach między płaskimi ścianami powierzchnia liczy się wprost z geometrii (walec / pasek) w ułamku milisekundy przy każdej zmianie wartości; dokładny podgląd z narożnikami dochodzi w tle w procesie liczącym (liczony tylko dla ostatniej wartości). Zastosuj zawsze liczy dokładny wynik.
- **Szybsze zatwierdzanie zaokrągleń**: zapis krawędzi do historii korzysta z mapy krawędź → ściany zamiast przeglądania wszystkich ścian. Pomiar (blok z 15 kieszeniami, 64 krawędzie): zaokrąglenie 2,3 s → 0,55 s, najdłuższe zacięcie okna przy zmianie promienia 340 ms → ok. 20 ms.
- **Przesuwanie kółkiem + lewym przyciskiem** (i prawym / Shift + lewym) działa w płaszczyźnie ekranu: na boki i w górę / w dół w każdym widoku, także patrząc prosto na wybraną płaszczyznę.

## RCCAD Desktop 0.4.47 — widok bez perspektywy, nowe okno tekstu, szyk szkiców na pochylonych ścianach

## Zmiany 0.4.47

- **Widok bez perspektywy (rzut równoległy) - domyślnie**: na widoku prosto na płaszczyznę bryły wyglądają jak na rysunku - ścianka zasłania to, co jest za nią, nic nie „odstaje” w bok jak przy patrzeniu na horyzont. Skala w środku widoku ta sama co dotąd; przybliżanie, przesuwanie i wskazywanie myszą działają tak samo.
- **Przycisk Perspektywa** na dolnym pasku (obok siatki) włącza dawny widok z perspektywą; wybór zapisuje się w ustawieniach.
- **Nowe okno Tekst**: kroki z obrazkami (Powierzchnia → Obszar napisu → Treść), duże pole treści, podgląd napisu w wybranej czcionce i stylu, styl B / I / AA na całą szerokość, obrazki przy wysokości liter i obrocie, przyciski Zatwierdź / Zamknij / Zmień powierzchnię zawsze na dole (treść przewija się na niskim ekranie).
- **Szyk szkicu na pochylonej ścianie**: kierunki X i Y szyku leżą teraz w płaszczyźnie szkicu (Z - prostopadle do niej), więc kopie zostają na tej samej ścianie i dają się od razu wyciągnąć albo wyciąć. Tak samo oś szyku kołowego dla szkicu. Szyk brył bez zmian (osie świata). Podpowiedzi przy osiach mówią, w jakim układzie działają.

## RCCAD Desktop 0.4.46 — szybkie narożniki blach i wycinanie wielu otworów

## Zmiany 0.4.46

- **Blacha ze ściankami bocznymi i powrotami**: zapas materiału w narożnikach jest zaokrąglany (10, 20, 50, 100 mm…), więc kolejny poziom gięć nie unieważnia już zapamiętanych cięć wszystkich kołnierzy. Pomiar (pudełko: 4 ścianki + 2 poziomy powrotów): 9. kołnierz 3,4 s → 0,66 s, 5. kołnierz 1,6 s → 0,47 s; wynik geometrii bez zmian.
- **Łączenie części blachy w procesie liczącym** (okno się nie zacina); kolizje gięć są wykrywane jak dotąd.
- **Cięcia narożników nadal na wielu rdzeniach**: budową blachy kieruje program, a cięcia kołnierzy jednego poziomu, łączenie i siatka liczą procesy - okno się nie zacina.
- **Wycinanie / dodawanie wielu profili naraz** (np. otwory z szyku): jedna operacja na bryłę ze wszystkimi narzędziami zamiast osobnej operacji i nowej siatki po każdym otworze. Pomiar: płyta 200×200 i szyk 12×12 otworów - wycięcie 5 min 14 s → ok. 4 s.
- **Wybór szkiców z grupy** (szyk „jeden element”): 144 profile w 0,95 s zamiast 20,7 s zamrożenia okna; opis kroku do historii liczony raz dla wszystkich profili.
- **Operacje logiczne i siatki wielu nowych obiektów w procesach liczących** - okno się nie zacina przy wycinaniu setek otworów; duże bryły najpierw zgrubnie, dokładna siatka w tle.
- Dokładna siatka trochę lżejsza (otwór R2 ma 32 odcinki zamiast 52) - liczy się 2x szybciej.

## RCCAD Desktop 0.4.45 — blacha bez zacinania okna

## Zmiany 0.4.45

- **Operacje na blasze w osobnym procesie**: kołnierz, zawinięcie, zmiana reguł, Rozłóż i Zegnij liczą się w procesie liczącym przypisanym do tej blachy (pamięta jej wcześniejsze cięcia), a okno tylko czeka na wynik - już się nie zacina. Pomiar (pudełko z 4 kołnierzami): najdłuższe zamarznięcie okna 1,5-1,8 s → ok. 0,06 s, przy tym samym czasie operacji.
- **Rozwinięcie przygotowywane w tle w osobnym procesie** (wcześniej w oknie, co je zacinało po każdej zmianie blachy). Rozłóż bierze je gotowe, a gdy jeszcze nie jest gotowe - liczy je proces, który ma blachę w pamięci.
- **Naprawione przesyłanie kształtów blach do procesów**: niektóre krawędzie blach nie dawały się odczytać po przesłaniu („UnExpected BRep_PointRepresentation”), program wyłączał wtedy procesy i liczył wszystko jeszcze raz - teraz kształty przechodzą w formacie BREP, który czyta wszystko.
- Błąd jednego zadania nie wyłącza już wszystkich procesów liczących.
- Dokładna siatka dużych brył liczy się w osobnym procesie (nie blokuje operacji na blachach); bez procesów bryła od razu dostaje dokładną siatkę (bez liczenia jej w oknie).

## RCCAD Desktop 0.4.44 — szyk jako jeden element, kierunki szyku, siatka

## Zmiany 0.4.44

- **Przyciąganie do siatki**: kursor klei się do narożników kratek prawie od razu (0,06 s zamiast 0,25 s) i przeskakuje po nich bez czekania, dopóki jest blisko siatki; zasięg przyciągania większy (do 9 px, nie dalej niż pół kratki).
- **Gęstsza siatka**: linie co najmniej co 8 px zamiast 12 px (rysowana siatka i przyciąganie zgodnie), także drobniejsze kroki 0,01-0,05 mm przy dużym przybliżeniu.
- **Szyk - Wynik „Jeden element”**: oryginał i kopie tworzą grupę - kliknięcie jednego zaznacza wszystkie (także na liście obiektów), wyciągnięcie / wycięcie jednego szkicu działa na wszystkie, przesuwanie i obracanie przenosi całą grupę (obrót wokół wspólnego środka), cięcie bryły szkicem z grupy tnie wszystkimi szkicami. Grupa zapisuje się w projekcie. Działa tylko, gdy wybierzesz tę opcję w oknie szyku.
- **Szyk prostokątny - kierunki**: strzałki przy każdej osi wybierają, w którą stronę od obiektu wyjściowego powstają kopie (w lewo / w prawo, w tył / w przód, w dół / w górę).
- **Nowe okno szyku**: tabela oś - ilość - odstęp - kierunek, wynik do wyboru ikonami (Osobno / Jeden element / Jedna bryła), przyciski zawsze na dole, treść przewija się na niskim ekranie.
- **Łatwiejsze wskazywanie szkiców na bryłach**: linia szkicu blisko kursora ma pierwszeństwo przed bryłą, na której leży, a zamknięty szkic na ścianie wygrywa ze ścianą - np. przy cięciu bryły szkicem nie zaznacza się już cała bryła.
- Panel Przetnij bryłę jest teraz ustawiany przy lewej krawędzi tak jak inne panele.

## RCCAD Desktop 0.4.43 — szybszy widok

## Zmiany 0.4.43

Pomiar: 4 płyty ze 100 zaokrąglonymi otworami (383 tys. trójkątów).

- **Zaznaczenie bryły bez przebudowy obrazu**: bryła zostaje w pamięci karty graficznej, zmienia się tylko kolor (i linie krawędzi). Zaznaczenie / odznaczenie: 631 ms → 121 ms (reszta to samo narysowanie klatki).
- **Cieniowanie liczone tablicami**: kierunki do cieniowania nowej siatki (po każdej operacji) liczone naraz zamiast punkt po punkcie w Pythonie: 0,54 s → 0,012 s na dużą bryłę, wynik identyczny.
- **Wskazywanie myszą bez przycinania** (przy każdym ruchu kursora):
  - krawędź pod kursorem: 261 ms → 10 ms (wszystkie odcinki krawędzi bryły liczone naraz, zasłonięcie sprawdzane tylko dla najbliższych),
  - ściana pod kursorem: 45 ms → 3 ms, narożnik: 72 ms → 3 ms (trójkąty w blokach - promień sprawdza najpierw bloki, potem tylko trójkąty w trafionych).
- Obracanie widoku: siatki były już wcześniej w pamięci karty graficznej, więc samo rysowanie klatki się nie zmienia.

## RCCAD Desktop 0.4.42 — płynniejsze wyświetlanie

## Zmiany 0.4.42

- **Duże bryły widać od razu**: bryła z wieloma ścianami (otwory, zaokrąglenia, blacha z gięciami - od 40 ścian) dostaje najpierw zgrubną siatkę, a dokładna liczy się w tle w procesach liczących i po chwili sama ją zastępuje (bez kroku historii). Płyta 200×200 ze 100 zaokrąglonymi otworami: wynik na ekranie po 0,47 s zamiast 3,8 s; dokładna siatka dochodzi w tle.
- **Szybsze przepisywanie siatki do wyświetlania**: trójkąty z OpenCascade trafiają do tablic jednym ruchem (zapis binarny w C++), zamiast punkt po punkcie w Pythonie: 0,62 s → 0,19 s dla dużej płyty. Wygląd bez zmian - ostre krawędzie, gładkie ściany zakrzywione.
- **Lżejsze podglądy na żywo** (wyciąganie, zaokrąglenie, skorupa, lustro, szyk, cięcie…): rzadsza siatka łuków, kilka razy szybsza przy bryłach z wieloma zaokrągleniami.
- Po cofnięciu i ponowieniu dokładne siatki biorą się z pamięci.

## RCCAD Desktop 0.4.41 — blacha liczona na wielu procesach

## Zmiany 0.4.41

- **Przycinanie kołnierzy w narożnikach w procesach liczących**: kołnierze jednego poziomu (np. cztery ścianki pudełka, potem cztery powroty) liczą się jednocześnie, każdy w innym procesie. Poziomy idą po kolei, bo kolejne gięcie dziedziczy koniec poprzedniego. Wynik jest identyczny jak przy liczeniu w jednym procesie (sprawdzone różnicą brył).
- **Każdy kołnierz trafia zawsze do tego samego procesu**, który pamięta jego wcześniejsze cięcia - dodawanie kolejnych kołnierzy dalej korzysta z zapamiętanych narożników i nie liczy wszystkiego od nowa.
- Zysk jest największy, gdy blacha liczy się od zera: zmiana reguł blach (szczelina, wycięcia, sposób łączenia), przeliczanie historii, otwieranie starszego projektu. Pomiar na 2 rdzeniach (pudełko 8 kołnierzy z wycięciami kwadratowymi): 3,6 s → 1,6 s; połączenie blacharskie 2,7 s → 2,3 s. Na komputerze z większą liczbą rdzeni zysk rośnie.
- Łączenie części blachy i rozwinięcie liczy jedna operacja OpenCascade, która już wcześniej używała wielu rdzeni.

## RCCAD Desktop 0.4.40 — procesy liczące

## Zmiany 0.4.40

- **Procesy liczące**: po otwarciu okna program uruchamia w tle osobne procesy (po jednym na rdzeń, najwyżej 8), które liczą naprawdę równolegle. Dopóki nie są gotowe - albo gdyby któryś przestał działać - wszystko liczy się jak dotąd.
- **Otwieranie projektu, cofanie / ponawianie i przeskoki w historii**: siatki i sprawdzenie wielu brył liczą się jednocześnie, każda bryła w innym procesie. Projekt z 6 płytami z otworami na 2 rdzeniach: 0,96 s → 0,60 s; z większą liczbą rdzeni zysk rośnie.
- **Przeliczanie historii** (edycja kroku, wstawienie kroku w środek): stany pośrednie nie są już siatkowane do wyświetlania - siatki liczą się tylko dla stanu, który widać (równolegle, w tle), a dla pozostałych dopiero wtedy, gdy do nich przejdziesz. Podgląd edycji kroku i otwieranie zapisu kompaktowego też nie liczą zbędnych siatek.
- Autotest spakowanego programu sprawdza, że procesy liczące uruchamiają się w wersji EXE.
- Liczbę procesów można zmienić zmienną środowiskową `RCCAD_WORKERS` (0 wyłącza procesy).

## RCCAD Desktop 0.4.39 — liczenie na wielu rdzeniach

## Zmiany 0.4.39

- **Siatka do wyświetlania liczona na wszystkich rdzeniach** procesora (po każdej operacji, otwarciu projektu, podglądach). Płyta 200×200 z setką zaokrąglonych otworów (235 ścian), na 2 rdzeniach: 6,6 s → 3,9 s. Na komputerze z większą liczbą rdzeni zysk jest większy.
- **Sprawdzanie poprawności bryły** po każdej operacji - wielowątkowo (ok. 1,5× szybciej na 2 rdzeniach).
- **Operacje logiczne OpenCascade** (budowanie, dzielenie, części gięcia blach) w trybie wielordzeniowym także tam, gdzie wcześniej domyślnie liczyły na jednym rdzeniu. Połącz / wytnij / część wspólna już wcześniej używały wielu rdzeni.
- Małe bryły liczą się tak jak dotąd - podział pracy opłaca się dopiero przy większej liczbie ścian.

## RCCAD Desktop 0.4.38 — spokojne zaznaczanie, fioletowy podgląd zaokrągleń, Przetnij bryłę

## Zmiany 0.4.38

- **Zaznaczenie w ciepłym niebieskim** zamiast jaskrawej zieleni (wypełnienie i obrys bryły).
- **Bryła zaznacza się tylko kliknięciem** lewym przyciskiem. Wynik operacji (wyciągnięcie, obrót, skorupa, połącz, zaokrąglenie, lustro, blacha, kołnierz, wklejanie, import…) nie zaznacza się sam; bryła wskazana wewnątrz narzędzia przestaje być zaznaczona po jego zamknięciu. Zaznaczenie zrobione kliknięciem zostaje.
- **Zaokrąglanie i fazowanie**: podświetla się tylko tworzona powierzchnia zaokrąglenia / fazy, w ciepłym fiolecie, widoczna także przez jeszcze ostry narożnik. Fragment bryły wokół krawędzi ani cała ściana (dwuklik) już się nie podświetlają.
- **Nowe narzędzie Przetnij bryłę** (zakładka Edycja), panel w stylu pozostałych, z ikonami metod:
  - **Płaszczyzna** - równoległa do XY, XZ albo YZ, przez środek bryły, z odsunięciem (pole albo przeciągnięcie strzałki),
  - **Ściana** - płaszczyzna klikniętej płaskiej ściany, z odsunięciem,
  - **Szkic** - linia, łuk albo zamknięty profil szkicu, cięcie prostopadle do szkicu przez całą bryłę,
  - **Bryła** - powierzchnia innej bryły (część wewnątrz i na zewnątrz; narzędzie zostaje).
  - Podgląd: zielona i pomarańczowa część, fioletowa płaszczyzna cięcia. **Zostaw**: obie części (osobne bryły), tylko zieloną albo tylko pomarańczową. Krok trafia do historii z opisem (np. „Przecięcie płaszczyzną YZ +10 mm”) i przelicza się po zmianie wcześniejszych kroków.

## RCCAD Desktop 0.4.37 — pewniejszy i mniejszy zapis historii

## Zmiany 0.4.37

- **Długie historie otwierają się poprawnie**: dotąd projekt z ponad 3000 kształtami w historii (np. 800 kroków z 4 bryłami) zapisywał się, ale przy otwieraniu pojawiało się „Projekt jest zbyt duży”. Teraz cała geometria jest w jednej paczce w pliku, a limity są sprawdzane już przy zapisie, tak samo jak przy otwieraniu.
- **Bez powtórzeń w opisie projektu**: dane blachy (stan, kołnierze, reguły) i opisy brył zapisują się raz i są wskazywane przez kroki - wcześniej powtarzały się w każdym kroku (dla 20 blach i 999 kroków ok. 37 MB, ponad limit otwierania).
- **Autozapis także przy otwartym narzędziu** (np. przy pracy w Kołnierzu) - zapisywane są zatwierdzone kroki.
- **Czytelne opisy kroków**: „Kołnierz 20 mm, 90°”, „Zawinięcie 8,5 mm”, „Przesunięcie X +15 mm, Z -2,5 mm”, „Obrót Z +30°”, „Wyciągnięcie 10 mm”, „Zaokrąglanie R 2 mm”, „Szyk ×3” - w podpowiedziach kroków, liście kroków i Edycji kroku.
- **Ostrzeżenie o limicie 999 kroków**: przy 950 krokach jeden komunikat, a gdy najstarsze kroki zaczynają wypadać - drugi (wcześniej znikały bez informacji).
- **Plik → Zapisz kompaktowo…**: mniejszy plik - kroki z przepisem zapisane bez geometrii i odtwarzane przy otwieraniu (co 10. krok i bieżący stan w całości). Przykład: blacha z kołnierzami 289 KB → 84 KB.
- Starsze pliki projektów otwierają się bez zmian.

## RCCAD Desktop 0.4.36 — szybsze gięcie blach

## Zmiany 0.4.36

- **Szybsze szukanie zmian** przy Rozłóż / Zegnij (i przy dodawaniu kołnierzy do blachy z otworami): program porównuje bryłę ze wzorcem tylko w obszarze, gdzie krawędzie się różnią (np. wokół otworu), a nie całe, prawie identyczne bryły. Wynik jest sprawdzany bilansem objętości, a przy niezgodności liczony dawnym sposobem. Pudełko z otworem: szukanie zmian 3,4 s → 0,05 s.
- **Rozwinięcie przygotowywane w tle**: po zmianie blachy (kołnierz, wycięcie, cofnij, otwarcie projektu), gdy nic się nie dzieje, program po cichu liczy rozwinięcie w osobnym wątku. Rozłóż, DXF i rysunek blachy biorą je potem gotowe. Pudełko z otworem: Rozłóż 3,5 s → 0,3 s, Zegnij 0,7 s → 0,3 s.
- **Natychmiastowy podgląd kołnierza / zawinięcia**: po kliknięciu krawędzi przy włączonym Zaginaj nowy kołnierz widać od razu (ok. 0,03 s, pomarańczowy), a dokładna blacha z narożnikami zastępuje go po przeliczeniu.
- Sprawdzona i odrzucona: pamięć jednakowych narożników - zysk ok. 10%, nie wart komplikacji.

## RCCAD Desktop 0.4.35 — zakładka Ulubione i Przybornik

## Zmiany 0.4.35

- Nowa zakładka **Ulubione** (pierwsza od lewej) ze stałym narzędziem **Przybornik** zaraz po Pliku.
- **Przybornik** otwiera okno ze wszystkimi narzędziami ze wszystkich zakładek (pogrupowanymi według zakładek, z ikonami). Kliknięcie kółka stawia zielony ptaszek i dodaje narzędzie do Ulubionych; strzałki ▲ ▼ ustawiają kolejność (pierwsze stoi zaraz po Przyborniku), numer pokazuje miejsce na pasku, a u góry widać podgląd paska.
- **Zastosuj** zapisuje wybór na stałe (także po ponownym uruchomieniu), **Zamknij** zamyka bez zmian, **Reset** odznacza wszystko.
- Narzędzie uruchomione z Ulubionych nie przełącza zakładki - zostajesz w Ulubionych.
- Ustawienia programu (Ulubione, zapamiętane ustawienia Kołnierza i Zawinięcia, kolejne w przyszłości) są w folderze **Ustawienia** obok `RCCAD Desktop.exe`. Po aktualizacji przenieś ten folder do nowej wersji - stare ustawienia wrócą. Ustawienia zapisane przez poprzednie wersje w profilu użytkownika są przenoszone do tego folderu automatycznie.

## RCCAD Desktop 0.4.34 — narożniki bez niechcianych wycięć

## Poprawki 0.4.34

- Narożnik dwóch kołnierzy miał zawsze automatyczne wycięcie, także przy **Wycięcie w narożniku: Brak** (Równolegle: szczelina w łuku do płyty, Blacharskie: otwór w miejscu spotkania łuków). Przy ustawionym kwadracie lub okręgu wychodziły dwa wycięcia.
- Teraz wycięcie zależy tylko od ustawienia. **Brak**: narożnik zamknięty - łuki gięć spotykają się po skosie, zostaje tylko szczelina między kołnierzami. Na rozwinięciu wspólny kwadrat stref gięcia jest podzielony skosem zamiast wycięty, więc blacha nadal się rozkłada, zgina i eksportuje do DXF. **Kwadrat / Okrąg**: jedno wycięcie o zadanej wielkości.
- **Równolegle**: pierwsza ściana dochodzi do zewnętrznej powierzchni sąsiedniej (styk), druga kończy się ustawioną szczeliną - bez otwartej kolumny w rogu. **Blacharskie**: obie ściany z prostymi końcami i szczeliną, łuki zamknięte.
- Dotyczy narożników pierwszego poziomu kołnierzy; kolejne poziomy gięć mają końce jak dotąd.
- **Starsze projekty**: zapisane blachy zachowują swój kształt; przy pierwszym rozłożeniu albo zgięciu (albo Reguły blach → Zastosuj do blachy) przechodzą na nową konstrukcję narożników razem z wykonanymi otworami.

## RCCAD Desktop 0.4.33 — przesunięta blacha dalej się rozkłada i zgina

## Poprawki 0.4.33

- Po **przesunięciu, obróceniu, Dopasowaniu albo Wyrównaniu** blachy nie dało się jej rozłożyć ani zgiąć (komunikat o zmianie na łuku). Ruch był traktowany jak edycja kształtu, a zapisany przepis blachy (płyta bazowa, krawędzie gięć) zostawał w starym miejscu.
- Teraz przepis blachy przenosi się razem z bryłą tym samym przekształceniem, a ruch nie oznacza blachy jako edytowanej. Rozłożenie, zgięcie (blacha wraca dokładnie w nowe miejsce), kolejne kołnierze i odtwarzanie z historii działają po ruchu.
- **Starsze projekty:** blachę przesuniętą w poprzedniej wersji cofnij do miejsca przed przesunięciem (Cofnij albo pasek historii) i przesuń ponownie.

## RCCAD Desktop 0.4.32 — nowy wygląd okien narzędzi

## Zmiany 0.4.32

- Okna w zakładkach **Bryła, Edycja, Wzory i Rysunek** oraz okno **Ofset** w szkicu: bez opisów drobnym drukiem (opisy są w podpowiedziach), bez przycisku **Anuluj**, każde ma **Zamknij**.
- Obrazki przy polach: kąt obrotu (Obrót), grubość ścianki (Skorupa), promień zaokrąglenia / odległość fazy (Edytuj bryłę - obrazek zmienia się z operacją), odległość (Ofset).
- **Szyk**: kolorowe strzałki osi przy wierszach X/Y/Z, oś obrotu wybierana trzema ikonami (Oś Z / X / Y) zamiast listy.
- Okna **Rysunku** (techniczny, automatyczny, blachy) mają ilustrację arkusza zamiast opisu.
- Pasek **Wyciągnięcia**: Zamknij zamiast Anuluj.
- **Przesuń / Obróć**: zamiast paska na dole prostokątne okno po lewej, z nagłówkiem, kolorowymi ikonami osi X/Y/Z (strzałki dla przesunięcia, łuki dla obrotu) i przyciskami Zastosuj / Zamknij.

## RCCAD Desktop 0.4.31 — okna blachy: Zawinięcie, Konwersja, wskazywanie blachy

## Zmiany 0.4.31

- **Zawinięcie** w stylu Kołnierza: bez opisu drobnym drukiem, obrazki przy polach (promień, maksymalna długość, szczelina), przyciski **Zatwierdź** (zapamiętuje ustawienia), **Zaginaj** (czerwony = wyginanie włączone, zielony = wyłączone), **Reset** i **Zamknij**.
- **Kołnierz**: dodany przycisk **Zamknij** (przyciski w dwóch rzędach: Zatwierdź · Zaginaj / Reset · Zamknij).
- **Konwertuj na blachę**: nowe okno z ilustracją, bez opisu drobnym drukiem, z odczytem **grubości blachy** i **wymiarów płyty** po kliknięciu ściany; przyciski Zamień na blachę i Zamknij.
- **Rozłóż blachę / Zegnij blachę**: gdy żadna blacha nie jest zaznaczona, po wybraniu narzędzia klikasz blachę w widoku (bryły podświetlają się pod kursorem).
- **Rozwinięcie DXF**: po wybraniu zawsze najpierw wskazujesz blachę do zapisania, potem plik.
- Usunięte narzędzie **Aktualizuj blachę**.

## RCCAD Desktop 0.4.30 — nowe okno Kołnierza

## Zmiany 0.4.30

- Okno **Kołnierz** bez opisu drobnym drukiem i bez okienka „Krawędź blachy”.
- Obok pól **Promień gięcia**, **Kąt** i **Długość kołnierza** obrazki pokazujące dane ustawienie. Domyślnie: R 0,5 mm, 90°, 5 mm.
- „Długość mierzona od strony” zostaje, bez opisu pod spodem (opisy są w podpowiedziach przycisków).
- Na dole: **Zatwierdź** (zapamiętuje ustawienia także po ponownym uruchomieniu), **Zaginaj** (czerwony - kliknięcie krawędzi dodaje kołnierz, zielony - wyginanie wyłączone) i **Reset** (ustawienia domyślne).
- **Zastosuj** w Regułach blach włącza Kołnierz od razu z wyginaniem (czerwony Zaginaj).

## RCCAD Desktop 0.4.29 — nowe okno Reguł blach

## Zmiany 0.4.29

- Okno **Reguły blach** bez opisu drobnym drukiem na górze.
- **Szczelina między kołnierzami**: obok pola obrazek pokazujący tę szczelinę. Domyślna szczelina to **0,1 mm**.
- **Wycięcie w narożniku**: trzy ikony do wyboru (brak, kwadrat, okrąg) na rozwiniętym narożniku.
- **Zastosuj do blachy**: gdy żadna blacha nie jest zaznaczona, program prosi o jej wskazanie kliknięciem (podświetla bryły pod kursorem) i przelicza ją po kliknięciu.
- Na dole: **Zastosuj** (zatwierdza ustawienia i włącza Kołnierz), **Zamknij** oraz **Reset** (zamiast Anuluj) - przywraca ustawienia domyślne.

## RCCAD Desktop 0.4.28 — automatyczne dopasowanie narożników i zawinięć

## Poprawki 0.4.28

- Usunięty przełącznik **Docinaj i przedłużaj narożniki**. Nowe operacje i zastosowanie Reguł blach zawsze włączają automatyczne dopasowanie do sąsiadów; ręczna flaga ze starszych zapisów pozostaje obsługiwana tylko do odtworzenia ich pierwotnej geometrii.
- Dopasowanie jest wybierane osobno dla narożników. Różne wysokości, długości i liczby gięć nie wyłączają prostych zakończeń, a jeden kołnierz na zewnątrz nie zmienia konstrukcji pozostałych narożników do wewnątrz.
- Dla zgodnych i niepełnych łańcuchów skierowanych do wnętrza program stosuje proste płaszczyzny zakończeń i uwzględnia następne łuki. Pozostałe konfiguracje zachowują dopasowanie powierzchniowe lub blacharskie zgodne z wybranym stylem.
- Długość zawinięcia jest teraz długością maksymalną. Odcinek powrotny dopasowuje się do dostępnej prostej części kołnierza, sąsiednich narożników blacharskich i przeciwległych zawinięć. Zapisany parametr maksymalny pozostaje zachowany, aby geometria mogła się ponownie wydłużyć po zwiększeniu miejsca.
- Rozłożenie, ponowne gięcie, edycja i eksport DXF korzystają z tych samych dopasowanych części. Narożne fragmenty rozwinięcia nie są dublowane. Rzeczywiste kolizje zwykłych ścian nadal powodują bezpieczne odrzucenie operacji.

**Starszy projekt:** wybierz blachę i zastosuj Reguły blach, aby przeliczyć ją automatycznie. Nie trzeba już włączać osobnego przełącznika narożników.

## Wcześniejsze wydanie 0.4.27 — połączenia równoległe według wzorca CAD

## Poprawki 0.4.27

- Zgodne, prostopadłe łańcuchy skierowane do wnętrza blachy otrzymują proste zakończenia: oba pierwsze boki kończą się przed wewnętrzną powierzchnią sąsiada, a kolejne poziomy zachowują stały koniec strony przechodzącej i prostą płaszczyznę końca drugiej strony. Docinanie uwzględnia także miejsce na następujący łuk.
- Konstrukcja została odtworzona z dostarczonego wzorca STEP i porównana bryłowo w obu kierunkach. Nie stosuje falistego obrysu sąsiedniego łańcucha do końców prostych ścian.
- Wspólny materiał w samym narożniku pierwszych łuków jest przypisany do jednego gięcia. Po rozłożeniu narożne fragmenty także mają jedno przypisanie i nie nakładają się przy współczynniku K mniejszym od 0,5. Ogólna kontrola kolizji pozostaje aktywna.
- Zachowana obsługa innych kątów, rozbieżnych łańcuchów i zawinięć. W takich konfiguracjach pozostaje poprzednia konstrukcja narożników. Jak dotychczas kolejność dodawania ścian wyznacza stronę przechodzącą.
- Starsze projekty rozpoznają poprzednią wersję konstrukcji, aby przenieść wykonane otwory i obsługiwane edycje podczas przeliczania. Zachowano nowsze usprawnienia szkicu, ofsetu, promieni i pamięci podręcznej.

**Starszy projekt:** zaznacz blachę → **Reguły blach → Równolegle → Zastosuj do zaznaczonej blachy**.

## Wcześniejsze wydanie 0.4.26 — poprawki ofsetu okręgu i wyciągania zaokrągleń

## Zmiany 0.4.26

- **Ofset okręgu**: okrąg narysowany poza środkiem układu dawał ofset przesunięty daleko od siebie (środek w podwójnej odległości). Teraz ofset jest współśrodkowy. Dotyczyło to też innych kształtów odsuwanych przez ofset.
- **Wyciągnij na zaokrągleniu krawędzi**: zaokrąglenie zmienia promień i zostaje styczne do ścian, zamiast doklejać pierścień, który wystawał jak osobna bryła. Wypukłe: Połącz zmniejsza promień (do ostrego narożnika), Wytnij zwiększa. Wklęsłe: odwrotnie.
- Poprawione wycinki walców zapisane w odwrotnym układzie (np. wklęsłe zaokrąglenia), które przy łączeniu dawały drugą, oddzielną bryłę.

## RCCAD Desktop 0.4.25 — ofset w szkicu

## Zmiany 0.4.25

- Nowe narzędzie szkicu **Ofset** (pod Wymiarem, nad Nożyczkami). Kliknij kształt szkicu: otwiera się okienko z wyborem **Na zewnątrz / Do wewnątrz** i polem odległości (od razu zaznaczonym do wpisania).
- Przy kształcie pojawia się pomarańczowa strzałka do przeciągania, jak przy wyciąganiu. Przeciągnięcie przez kształt przełącza stronę. Przerywana linia pokazuje wynik na żywo.
- Działa dla prostokątów, okręgów, owali, wielokątów, obrysów z linii, łuków i pojedynczych linii, na każdej płaszczyźnie i ściance. Narożniki zostają ostre, oryginał zostaje. Zastosuj / Enter dodaje kształt, Esc wybiera inny. Zbyt duży ofset do środka pokazuje komunikat.

## RCCAD Desktop 0.4.24 — wyciąganie ścian walcowych

## Zmiany 0.4.24

- **Wyciągnij** pozwala teraz wskazać ścianę walcową: wewnętrzną ściankę otworu albo zewnętrzną powierzchnię walca. Najechanie podświetla ścianę, kliknięcie ją wybiera, bez nowych przycisków i opcji.
- Wartość dodatnia dodaje materiał (walec grubszy, otwór mniejszy). Wartość ujemna wycina (walec cieńszy, otwór większy). Operacja Połącz / Wytnij dobiera się sama.
- Działa także na wycinkach walca (np. zaokrągleniach). Krok trafia do historii i przelicza się po zmianie wcześniejszych kroków. Zbyt duże zmniejszenie walca pokazuje komunikat zamiast usuwać bryłę.

## RCCAD Desktop 0.4.23 — porządki w zakładkach i nowe ikony blachy

## Zmiany 0.4.23

- **Dopasowanie i Wyrównanie** przeniesione z zakładki Bryła do zakładki **Edycja**.
- **Nowe ikony w zakładce Blacha** (na przyciskach i w nagłówkach okienek):
  - Konwertuj na blachę - klocek zamieniający się w cienką blachę z gięciem,
  - Reguły blach - narożnik pudełka ze szczeliną i wycięciem oraz zębatka ustawień (zamiast „linijki”),
  - Zawinięcie - koniec blachy zawinięty o 180° nad siebie ze strzałką wokół zagięcia.

## Zmiany 0.4.22

- **Bryła → Dopasowanie:** animowane strzałki „w lewo 45°” i „w prawo 45°” obracają przesuwaną bryłę co 45° wokół osi prostopadłej do ścian, przez ich wspólny środek - ściany dalej przylegają, a środki się pokrywają. Bieżący kąt widać między strzałkami, podgląd odświeża się od razu, a kąt zapisuje się w historii.

## Zmiany 0.4.21

- **Bryła → Dopasowanie:** kliknij ścianę bryły do przesunięcia, potem ścianę drugiej bryły. Pierwsza bryła obraca się i przesuwa tak, że jej ściana przylega do ściany docelowej, a środki obu ścian się spotykają.
- **Bryła → Wyrównanie:** kliknij ścianę bryły do przesunięcia, potem ścianę wzorcową. Cała pierwsza bryła przesuwa się bez obracania wzdłuż kierunku ściany wzorcowej, aż obie ściany leżą na tej samej wysokości - w każdej płaszczyźnie.
- Oba narzędzia mają podgląd nowego położenia, zatwierdza się je Zastosuj albo Enter, trafiają do historii (cofanie, ponowne przeliczanie po zmianie wcześniejszych kroków).

## Zmiany 0.4.20

- **Blacha → Kołnierz → Długość mierzona od strony:** zostały dwie opcje (zamiast czterech z 0.4.19):
  - **Zewnętrzna** (domyślna) - długość od wierzchołka kołnierza do zewnętrznej strony blachy; gdy na końcu kołnierza jest kolejne gięcie - od zewnętrznej do zewnętrznej strony. Przykład: blacha 1 mm, 5 mm: w środku 4 mm, między dwoma gięciami 3 mm.
  - **Wewnętrzna** - od wierzchołka do wewnętrznej strony, przy kolejnym gięciu od wewnętrznej do wewnętrznej. Przykład: 5 mm, z grubością 6 mm, przy dwóch gięciach 7 mm.
- **Płyta też:** wymiar płyty jest wymiarem zewnętrznym albo wewnętrznym gotowej blachy - np. pudełko z płyty 100 × 50 mm z wymiarami zewnętrznymi ma na zewnątrz dokładnie 100 × 50 mm.
- **Kąty:** dla kąta prostego i ostrego między ściankami wymiar sięga do przecięcia przedłużonych powierzchni, dla rozwartego - do środka łuku gięcia, zawsze wzdłuż kołnierza.
- Dołożenie gięcia na końcu kołnierza nie wydłuża go: jego wymiar obejmuje już nowe gięcie.
- Starsze projekty (także z 0.4.19) zachowują swoje wymiary.

## Zmiany 0.4.19

- **Blacha → Kołnierz → Długość mierzona od:** cztery sposoby interpretacji długości kołnierza, zapisywane osobno dla każdego gięcia:
  - **Prosta** - sam prosty odcinek za łukiem (jak dotychczas),
  - **Powierzchnie zewnętrzne** - od przecięcia zewnętrznych powierzchni kołnierza bazowego i nowego kołnierza; prosta część = L − (R + t)·tg(α/2),
  - **Powierzchnie wewnętrzne** - od przecięcia powierzchni wewnętrznych; L − R·tg(α/2),
  - **Styczna do zagięcia** - od linii stycznej do zewnętrznej strony zagięcia, prostopadłej do nowego kołnierza; L − (R + t) dla α ≥ 90°.
- Dotychczasowa opcja „Długość kołnierza jako wymiar zewnętrzny” (Reguły blach) odpowiada Powierzchniom zewnętrznym; starsze projekty zachowują swoje wymiary.

## Zmiany 0.4.18

- **Wymiary linii gięcia na każdym rysunku blachy:** łańcuch wymiarów od zewnętrznych krawędzi blachy przez wszystkie linie gięcia (krawędź - gięcie - gięcie - ... - krawędź) w obu kierunkach - w Rysunku blachy do gięcia oraz w zwykłym Utwórz rysunek / Rysunek automatyczny rozłożonej blachy. Opcja „Wymiary linii gięcia” w oknie rysunku. Krótkie wartości na końcach łańcucha stoją za krawędzią, żeby się nie nakładały.
- **Szkic:** przyciąganie (z tym samym opóźnieniem) i znacznik działają już przed pierwszym kliknięciem - widać, w którym punkcie zacznie się kształt.

## Zmiany 0.4.17

- **Rysunek rozłożonej blachy:** widok izometryczny pokazuje blachę zgiętą, a rzuty (z góry, z przodu, z boku) nadal rozwinięcie z liniami gięcia. Dotyczy Utwórz rysunek, Rysunek automatyczny i Rysunek blachy do gięcia (tam widok izometryczny można dołączyć).
- **Szkic na ściance:** główny krzyż osi w tle jest ukryty, widać tylko krzyż ścianki; wraca po wyjściu ze szkicu.

## Zmiany 0.4.16

- **Rysunek → Rysunek blachy do gięcia:** kliknij blachę (zgiętą albo rozłożoną). Powstaje rozwinięcie widziane od góry blachy z wymiarami całości, łańcuchem wymiarów od krawędzi do linii gięcia i między liniami gięcia, opisem każdego gięcia (GÓRA / DÓŁ, kąt, promień), średnicami otworów oraz grubością, promieniem gięcia, współczynnikiem K i rozmiarem rozwinięcia.
- **Kierunek linii gięcia:** ściana wybrana przy „Konwertuj na blachę” jest zawsze górą blachy. Wcześniej przy niektórych proporcjach płyty górą stawał się spód, przez co rozwinięcie leżało odwrócone, a linie gięcia w górę były przerywane. Blachy zamienione we wcześniejszych wersjach zachowują zapisany układ — w razie potrzeby zamień płytę na blachę ponownie.
- **Linie gięcia na rysunku** można wymiarować (Wymiaruj, Odległość) i mierzyć (Mierz) jak krawędzie.
- **Szybsze dodawanie gięć:** cięcia narożników, które się nie zmieniają, nie są liczone ponownie (np. pudełko z czterema ściankami i zagięciami: łącznie ok. 1/3 krócej).

## Zmiany 0.4.15

- **Przyciąganie w szkicu z opóźnieniem:** kursor w ruchu nie klei się do niczego; gdy zatrzymasz go na chwilę (ok. 0,25 s) przy punkcie, przyciąga się do narożnika kratki siatki, punktu lub środka szkicu, krawędzi, okręgu, przecięcia albo do krawędzi i narożnika ścianki, na której rysujesz. Drobne drżenie ręki nie gubi złapanego punktu. Alt wyłącza przyciąganie.
- **Płynny kursor:** wyszukiwanie punktów przyciągania jest ok. 1000 razy szybsze (np. 40 kształtów w szkicu: z ok. 380 ms do poniżej 1 ms na ruch myszy).
- **Krzyż osi na ściance:** szkic na ściance bryły pokazuje tymczasowy krzyż osi (czerwona U, zielona V) przez środek ścianki, jak osie głównej siatki.
- **Strzałki** (także z bloku numerycznego) przesuwają widok w czasie szkicowania; Shift + strzałka - większy krok.
- **Wyciąganie do elementu + Wytnij** wycina także bryłę wskazaną jako cel, gdy narzędzie w nią wchodzi. Połącz nadal dołącza wyciągnięcie tylko do bryły, z której wychodzi profil.

## Zmiany 0.4.14

- **Linie gięcia na rysunku technicznym.** Rysunek rozłożonej blachy oraz rysunek z wczytanego pliku DXF (Rysunek → Załaduj plik) pokazują linie gięcia: w górę linią ciągłą, w dół przerywaną. Linie są przycięte do obrysu blachy (także wokół otworów) i nie są traktowane jak kontur.
- **Rozwinięcie DXF:** warstwa BEND_DOWN ma przerywany typ linii GIECIE_DOL, BEND_UP - ciągły.
- **Szybciej:** rozkładanie nieedytowanej blachy kilka razy szybciej (np. pudełko z czterema ściankami: z ok. 16 s do ok. 2 s), eksport rozwinięcia DXF z ok. 5 s do poniżej 1 s, a wczytanie takiego DXF w zakładce Rysunek z ok. 4 s do ułamka sekundy - krzywe są wczytywane jako pojedyncze krzywe zamiast tysięcy odcinków, więc okno rysunku nie zwalnia.
- **Wytnij** usuwa także bryły leżące w całości w wycinanym obszarze i wycina wszystko napotkane po drodze.

## Poprawki 0.4.13

- **Wyciąganie do elementu innej bryły:** bryła wskazana jako cel wyznacza tylko wysokość. Połącz dołącza wyciągnięcie do bryły, z której wychodzi profil, a Wytnij i Wspólna działają na bryłach napotkanych po drodze. Wskazana bryła pozostaje bez zmian (również przy przeliczaniu historii). Gdy cel leży na tej samej bryle co profil (np. wyrównanie schodka), działa jak dotychczas.
- **Pole odległości** jest aktywne i zaznaczone zaraz po wybraniu profilu (i po wskazaniu elementu), więc wymiar można od razu wpisać z klawiatury i zatwierdzić Enterem.

## Nowości 0.4.12

- **Bryła → Wyciągnij → Kierunek: Oba końce.** Wskazana ściana (albo szkic na niej) i przeciwległa, równoległa ściana bryły wyciągają się o tę samą odległość, np. góra i dół sześcianu albo oba denka walca. Działa z łączeniem i wycinaniem oraz przy przeliczaniu historii.
- **Rysunek → Załaduj plik.** Płaski rysunek SVG albo DXF z komputera otwiera się w oknie rysunku technicznego jako rzut z góry: wymiary, średnice, osie, tabelka i zapis do PDF, DXF, SVG lub JPG. Jednostki z pliku są przeliczane na milimetry; okręgi i łuki pozostają prawdziwymi okręgami.
- **Blacha:** panele Konwertuj na blachę, Kołnierz, Zawinięcie i Reguły blach mieszczą się na ekranie — treść przewija się, a przyciski Zatwierdź / Anuluj / Zamknij są zawsze widoczne na dole.
- **Rozwinięcie DXF:** nowa ikona oraz linie gięcia przycięte do obrysu blachy — nie wychodzą poza kontur przy ukosach, wycięciach i szczelinach w narożnikach.

## Nowość 0.4.11

- **Bryła → Wyciągnij → Zakres: Do elementu.** Po wybraniu profilu kliknij płaszczyznę (XY, XZ, YZ), ścianę bryły, krawędź albo punkt (wierzchołek bryły lub punkt szkicu). Bryła sięga dokładnie do wysokości wskazanego elementu, mierzonej wzdłuż normalnej profilu.
- Element pod kursorem jest podświetlany; dla skośnej krawędzi liczy się punkt najbliżej kursora, dla ściany równoległej do profilu jej rzeczywista wysokość. Kliknięcie innego elementu zmienia wysokość, a ręczna zmiana odległości lub przeciągnięcie strzałki odłącza element.
- Działa ze wszystkimi operacjami (Nowa, Połącz, Wytnij, Wspólna). Dotychczasowe wyciąganie na odległość pozostaje bez zmian.

## Poprawki 0.4.10

- Można dodać zawinięcia na czterech krawędziach płyty, również od spodu, oraz na końcach istniejących kołnierzy.
- Zawinięcia podlegają trybom **Równolegle** i **Blacharskie**: odcinki powrotne otrzymują odpowiednio styk prosty lub docinanie blacharskie. Przy podstawie łuk zawinięcia nie jest sztucznie przedłużany przez narożnik.
- **Rozłóż blachę**, **Zegnij blachę**, **Aktualizuj blachę** i eksport rozwinięcia DXF obsługują zawinięcia. Rozwinięcie uwzględnia łuk 180°, odcinek powrotny, rzeczywisty promień ograniczony szczeliną oraz współczynnik K.
- Zachowywane są obsługiwane edycje na płaskiej i zgiętej blasze, w tym otwory na odcinku powrotnym i wycięcia przez łuk, oraz historia i zapis projektu.
- Naprawione rozpoznawanie dolnej strony blachy po zmianie położenia środka masy oraz rozwinięcie zawinięć blacharskich przy zerowej szczelinie narożników.

Promień zawinięcia, jak dotychczas, jest ograniczony do połowy szczeliny od powierzchni. Współczynnik K dobierz do materiału i prób gięcia. Rzeczywiste kolizje materiału lub nachodzące na siebie rozwinięcia nadal są zgłaszane bez utraty modelu.

## Poprawki 0.4.9 — prostsze łączenia równoległe


- Uproszczone podcięcia narożników w opcji **Równolegle**, zwłaszcza przy wielopoziomowych gięciach z końcowym kołnierzem 45°. Drobne zawijasy i dodatkowe walcowe powierzchnie spoiny zastąpione prostymi podcięciami w przekroju naroża.
- Uproszczenie dotyczy końców kołnierzy. Powierzchnie walcowe blachy zachowują zadane promienie i grubość; proste ścianki zachowują dotychczasowy styk równoległy i luz. Przy samych łukach pozostaje lokalny luz technologiczny.
- Docinanie jest zachowawcze: nie dodaje materiału powodującego kolizje. Testy sprawdzają też kąty ostre i rozwarte, kierunki gięć, rozwinięcie oraz aktualizację starszych projektów z wykonanymi otworami.
- Zachowana rekonstrukcja wcześniejszych wersji narożników pozwala przenieść edycje z projektów 0.4.6–0.4.8 podczas przeliczania blachy.

**Przeliczenie modelu:** zaznacz blachę → **Reguły blach → Równolegle → Zastosuj do zaznaczonej blachy**.

## Poprawki 0.4.8 — narożniki równoległe


- Poprawiona konstrukcja **Równolegle** dla ścian pochylonych i kolejnych poziomów gięć. Koniec ściany jest dopasowany do rzeczywistego obrysu sąsiedniego łańcucha gięć, także na łukach.
- Usunięte nadmiarowe narożne wypustki przy 45° i 135° oraz wybrania i resztkowe fragmenty przy wielokrotnych gięciach 90°. Grubość, promienie, kąty i długości kołnierzy pozostają zapisane według dotychczasowych zasad.
- Szczelina jest odmierzana prostopadle do stykających się powierzchni, również gdy są pochylone lub walcowe. Nie jest wycinana kilkoma przesuniętymi kopiami sąsiednich ścian.
- Wielopoziomowe połączenia równoległe objęte testami tworzą teraz jedno rozwinięcie bez odłączonych drobnych fragmentów.
- Projekty z konstrukcją z wersji 0.4.6/0.4.7 są rozpoznawane przy przeliczaniu, aby odróżnić stare narożniki od wykonanych otworów i zachować obsługiwane edycje przy przejściu na poprawiony model.
- Buforowane są analityczne narzędzia docinania, dzięki czemu jednakowe ściany i kolejne przeliczenia korzystają ze wspólnych wzorców przekroju.

**Istniejący model:** zaznacz blachę → **Reguły blach → Równolegle → Zastosuj do zaznaczonej blachy**. Operację można cofnąć. Nie trzeba zmieniać promienia ani długości gięć.

## Nowe funkcje 0.4.7

- **Rozłóż blachę** tworzy edytowalną płaską bryłę o rzeczywistej grubości. Zapisane promienie, kąty, kierunki i reguły pozostają powiązane z modelem.
- **Zegnij blachę** przywraca poprzedni układ gięć, zachowując wykonane zmiany. Na prostych ścianach można korzystać ze szkiców, wycinania, dodawania materiału i zaokrągleń także w stanie zgiętym.
- **Aktualizuj blachę** sprawdza przenoszenie zmian i przebudowuje bieżący stan bez przełączania płasko/zgięte.
- Wycięcia wykonane na płasko przez całą grubość mogą przechodzić również przez łuk gięcia oraz granicę podstawy, łuku i kołnierza. Kontur jest odwzorowywany na powierzchni walcowej, a nie na siatce podglądu.
- Historia, cofanie, ponawianie i zapis projektu zachowują opis blachy. Dodanie kolejnego kołnierza lub zastosowanie nowych reguł nie usuwa obsługiwanych otworów i innych zmian.
- Rozwinięcie DXF uwzględnia wykonane otwory i zachowuje krzywe cięcia, w tym okręgi. Eksport do lasera wymaga jednej części o jednakowej grubości; linie gięcia pozostają na osobnych warstwach.
- Zawinięcia, rozwinięcia z nakładaniem lub osobnymi fragmentami oraz miejscowe kieszenie/zaokrąglenia zmieniające grubość samego łuku nie są jeszcze obsługiwane. Proste wiercenie w zakrzywionej ścianie może nie odpowiadać wycięciu rozwijanemu przez grubość. W tych przypadkach polecenie zatrzymuje się, zachowując bieżący model i wszystkie wykonane zmiany.

**Użycie:** zaznacz blachę → Rozłóż blachę → zatwierdź edycję zwykłymi narzędziami → Zegnij blachę. Po edycji zgiętej blachy można wybrać Aktualizuj blachę lub ponownie ją rozłożyć.

## Poprawki 0.4.6

- W regułach blach pozostały dwa sposoby łączenia: **Równolegle** i **Blacharskie**. Usunięto osobny przycisk „Skośnie”. Stare projekty z takim zapisem nadal można odtwarzać; panel proponuje dla nich „Blacharskie”.
- Połączenia równoległe działają także na kołnierzach kontynuowanych następnym gięciem. Ścianki dochodzą do powierzchni sąsiada, zamiast automatycznie przechodzić na ukos 45°. Zakończenia łuków i prześwit są dopasowywane do rzeczywistego materiału sąsiednich gięć.
- Podczas konwersji na blachę, dodawania kołnierzy i zawinięć nie jest podświetlana na zielono cała zaznaczona bryła. Wskazanie ściany lub krawędzi pozostaje widoczne. Po zamknięciu narzędzia wraca zwykłe podświetlenie zaznaczonego obiektu.
- Aby przeliczyć istniejący model: zaznacz blachę → **Reguły blach → Równolegle → Zastosuj do zaznaczonej blachy**.
- Nowe testy sprawdzają brak ukośnych powierzchni w wielopoziomowych połączeniach równoległych, styki pochylonych ścian oraz zaznaczanie podczas pracy narzędzia.

## Poprawki 0.4.5

- Usunięta blokada wspólnych narożników dla zwykłych gięć innych niż 90°. Cztery boki podstawy można teraz zagiąć np. o 135° przy włączonym docinaniu narożników.
- Istniejące docinanie przestrzenne łuków i prostych części kołnierzy działa również dla kątów ostrych i rozwartych. Kontrola przenikania materiału pozostaje aktywna.
- Testy obejmują dziesięć kątów od 15° do 165°, rzeczywistą szczelinę narożnika, promienie, grubość, mieszane kąty i budowanie kolejnych kołnierzy krok po kroku. Test uruchamiany przez EXE sprawdza dodatkowo cztery boki po 135°.
- Nie jest to potwierdzenie zgodności każdego narożnika z Fusion 360. Zakrzywione przejścia wprowadzone w 0.4.4 nadal dotyczą gięć 90°; inne kąty korzystają z docinania płaszczyzną. Zawinięcia wymagają wyłączenia docinania wspólnych narożników.

## Poprawki 0.4.4

- Nowe łączenie **Blacharskie**: prostopadłe zakończenia pionowych ścian, symetryczna szczelina i ukośne połączenia sąsiednich poziomych kołnierzy.
- Wycięcia przy gięciach podążają za łukiem od końca poprzedniej ściany do końca następnego kołnierza. Zakrzywione są powierzchnie zakończeń; właściwe powierzchnie gięcia pozostają walcowe i zachowują promień oraz grubość.
- Nowe zakrzywione przejścia są sprawdzone dla gięć 90°, takich jak we wzorcu. Dla pozostałych kątów pozostaje dotychczasowe przycinanie łuków.
- Zakończenia pasujących ścian są dopasowywane również przy różnych wysokościach. Rozchodzące się kołnierze nadal mają proste końce.
- Nowy sposób jest domyślny przy nowej konwersji na blachę. Zapisane wcześniej projekty zachowują swoje reguły. Aby zastosować go w istniejącym projekcie: zaznacz blachę → **Reguły blach → Blacharskie → Zastosuj do zaznaczonej blachy**.
- Reguły odczytują zapisane szczeliny, wycięcia i ustawienia przed ich zmianą. Zmiana typu łączenia nie resetuje tych wartości.
- To zmiana konstrukcji gięć i narożników. Dotychczasowe liczenie długości, umiejscowienie podstawy i gabaryty nie zostały zmienione. Dopasowanie wymiarowania do innych programów pozostaje osobnym zadaniem.

## Poprawki 0.4.3

- Kołnierze rozchodzące się w różne strony nie są już automatycznie przycinane pod 45° tylko dlatego, że wyrastają ze wspólnego narożnika podstawy.
- Gdy części nie przecinają się, końce są prowadzone prosto od rzeczywistej krawędzi poprzedniego gięcia. Dotyczy to również dalszych poziomów przy krótszej sąsiedniej ścianie.
- Wspólny ukos pozostaje przy rzeczywistych połączeniach. Przed zachowaniem prostego zakończenia sprawdzane jest przecięcie materiału.
- Dodane testy: trzy powroty do środka i jeden na zewnątrz, zmiana dowolnej z czterech stron, dalsze odwrócone gięcia oraz sprawdzenie prostopadłych zakończeń.

## Poprawki 0.4.2

- Narożniki są dopasowywane osobno dla łuku gięcia i prostej części kołnierza. Dalsze poziomy nie są już ucinane do pierwotnej szerokości płyty.
- Usunięte nadmierne przerwy przy kołnierzach do środka i na zewnątrz. Odstęp jest liczony od bieżących powierzchni, a nie promienia pierwszej ściany albo zasięgu całego przyszłego łańcucha.
- Cztery ściany po 5 mm można budować kolejno, dodając dalsze gięcia i odwracając ich kierunek. Przejściowy brak kołnierza na sąsiedniej stronie nie wywołuje fałszywej kolizji.
- Ciągłe ukosy przechodzą przez łuki i poziomy kontynuowane następnym gięciem. Pasujące końcowe odcinki mogą mieć styk równoległy; inne końce są dopasowywane skośnie.
- Nadal odrzucane są rzeczywiste przecięcia materiału i przypadki, w których narożniki usuwają cały swobodny koniec kołnierza.
- W **Regułach blach** przycisk **Zastosuj do zaznaczonej blachy** przelicza istniejącą blachę bez dodawania nowego gięcia. Użyj go również po otwarciu projektu zapisanego w 0.4.1; dobierz wcześniej szczelinę i sposób łączenia. Przeliczenie można cofnąć.

## Dotychczasowe funkcje


- Naprawiony wybór końca kołnierza przy wymiarze zewnętrznym. Każde gięcie zachowuje własny sposób wymiarowania.
- Odwracanie kierunku gięcia, kolejne gięcia na końcach kołnierzy, różne kąty i kierunki.
- Odrzucanie podwójnego gięcia tego samego końca, błędnych zależności i nakładania materiału w niezależnych łańcuchach.
- Przebudowa przez grupowanie operacji Boolean zamiast osobnego łączenia każdej bryły.
- Rozwinięcie DXF 1:1 w mm: zamknięty kontur `CUT`, osobne warstwy `BEND_UP`/`BEND_DOWN`, współczynnik K i naddatek gięcia `BA = kąt(rad) × (R + K × t)`.
- Eksport działa w tle i zapisuje atomowo; błąd nie zastępuje istniejącego pliku.

## Użycie

1. Wyciągnij prostokątny szkic na grubość blachy. W zakładce **Blacha** wybierz **Konwertuj na blachę** i płaską ścianę.
2. W **Regułach blach** ustaw K dla materiału. Dla rozwinięcia wielu boków wyłącz **Docinaj i przedłużaj narożniki**, a wycięcie narożne ustaw na **Brak**, zanim dodasz kołnierze.
3. Dodawaj **Kołnierze**; na końcu kołnierza można dodać kolejne gięcie. Ustaw kąt, promień, długość i ewentualnie **Odwróć kierunek gięcia**.
4. Zaznacz jedną blachę w drzewie obiektów i wybierz **Rozwinięcie DXF**. W CAM tnij tylko warstwę `CUT`. Warstwy gięcia nie są przeznaczone do cięcia.

## Ograniczenia tej wersji

Rozwinięcie obejmuje prostokątne płyty i niezależne łańcuchy kołnierzy. Nie rozwija docinanych narożników, wycięć narożnych ani zawinięć. Otwory i inne zmiany dodane poza historią blachy blokują eksport, aby nie zniknęły z pliku cięcia. Docinanie narożników w modelu 3D obsługuje sąsiednie pierwsze kołnierze 90°; dalsze gięcia mogą mieć inne kąty. Dla innych kątów pierwszych ścian trzeba wyłączyć docinanie.

Domyślne K=0,44 wymaga sprawdzenia na konkretnym materiale i giętarce. Eksport nie dodaje kompensacji szczeliny lasera; wykonuje ją CAM. Ta wersja nie oferuje pełnego rozwijania dowolnych modeli jak Fusion 360.

## Instalacja Windows

Pobierz `RCCAD-Desktop-Windows-x64.zip`, rozpakuj w całości i uruchom `RCCAD Desktop.exe`. Zachowaj katalog `_internal`. `SHA256.txt` zawiera sumę kontrolną paczki. Wydanie powstaje dopiero po testach źródeł i autotestach gotowego EXE, obejmujących również trzy gięcia i odczyt wyeksportowanego DXF.

## 0.5.106
- Wycinanie/wyciąganie w bryle z obrotu: kształty w argumentach `functools.partial` (wytwórcy operacji) i słownikach są teraz kopiowane przed przekazaniem do kolejki procesów liczących (`workers._detach`) - wcześniej wątek kolejki mógł je serializować, gdy okno je siatkowało (błąd sterty 0xc0000374).

## 0.5.107
- Zawieszenie/wyłączenie przy wycinaniu (wyciągnięcie) po chwili bezczynności: wątek „przygotowania historii w tle" (`_warm_history`) kopiował kształty bryły do procesów liczących (do 30 s), gdy podgląd wyciągnięcia liczył boolean na tych samych bryłach (błąd sterty 0xc0000374 w `work`). Teraz zadanie w tle kopiuje kształty tylko, gdy nie trwa żadne zadanie pierwszoplanowe i od ostatniego ruchu myszy minęła sekunda; start zadania pierwszoplanowego czeka na kopię w toku.

## 0.5.108
- Prawdziwe gwinty (eksport STL/STEP, „zamień na rzeczywisty"): zakończenia zwojów na wolnych końcach (czoło śruby, wlot otworu/nakrętki) mają fazę ~45° od średnicy dna do wierzchołka - zęby zbiegają do zera zamiast kończyć się ostrym, pełnym zębem, co ułatwia wkręcanie i nakręcanie. Koniec gwintu przy kołnierzu / dnie otworu nie jest fazowany (naturalny wybieg).

## 0.5.109
- Nowe narzędzie: Bryła → Śruby i nakrętki (generator). Komplet (nakręcone albo obok siebie do druku) lub osobno; gwinty M, M×P, UNC, UNF, G, Tr, Rd, butelkowe i własny; łby: sześciokątny, z kołnierzem, kwadratowy, walcowy, soczewkowy, stożkowy, półokrągły, bez łba (pręt, set/grub); napędy: imbus, Torx, Torx z kołkiem, Phillips, Pozidriv, płaski, kwadrat, dwa otwory, tri-wing; nakrętki: sześciokątna (zwykła, niska, długa), kwadratowa, z kołnierzem, samohamowna, kołpakowa, skrzydełkowa, okrągła radełkowana, koronowa; gwint na całej długości albo na zadanej; fazy łba, końca śruby i nakrętki; luz do druku 3D; opcjonalnie prawdziwe zwoje. Krok historii „Śruby i nakrętki” (dwuklik edytuje).

## 0.5.110
- Zawieszenie i zamknięcie programu po wyciągnięciu / wycięciu: argumenty zadań dla procesów liczących są teraz serializowane od razu w wątku wołającym (pod blokadą OCC, na prywatnych kopiach kształtów), a nie w wątku kolejki multiprocessing (`_feed`), który mógł czytać kształty okna w tym samym czasie, gdy okno je siatkowało / zmieniało (błąd sterty 0xc0000374). Obejmuje to także kształty ukryte w obiektach (np. bryły) - wcześniej kopiowane były tylko kształty w krotkach, listach, słownikach i `functools.partial`.

## 0.5.114
- Przekładnie → nowe narzędzie „Układy przekładni”: planetarna (słońce, 2-8 satelitów, koło koronowe, nośnik z osiami; kontrola warunku składania i przełożenia), koło z zębatką (prawdziwe zęby, także skośne), para jodełkowa (opcjonalny rowek środkowy), para stożkowa (zęby proste, osie 90°, przybliżenie Tredgolda) oraz ślimak ze ślimacznicą (prawdziwy zwój, 1-6 zwojów, ślimacznica przycięta ślimakiem; ostrzeżenie o samohamowności). Krok historii „Układ przekładni”, edycja dwuklikiem, podgląd B-Rep w tle.
- Ograniczenia: koła stożkowe to przybliżenie Tredgolda (nie dokładna geometria sferyczna); ślimacznica nie ma gardzieli, jej zęby powstają przez przycięcie ślimakiem; układy nie mają jeszcze symulacji obrotu (Symulacja przekładni działa na parach z generatora).

## 0.5.115
- Obrys konturów obrazu: kontury zagnieżdżone (wnętrza liter, otwory) trafiają teraz do jednego szkicu z konturem zewnętrznym, więc wycięcie / wyciągnięcie zostawia pierścień zamiast wycinać także wnętrza.
- Wycięcie: gdy narzędzie dotyka bryły, ale operacja się nie powiodła, program podaje prawdziwy powód zamiast mylącego „Nie ma bryły, z którą można wykonać tę operację”.

## 0.5.116
- Wycięcie w jedną stronę: gdy narzędzie mija bryłę albo niczego nie zabiera (np. szkic obrysu leży pod / nad bryłą, a wycięcie idzie w przeciwną stronę), program wycina w stronę bryły zamiast pokazywać „Nie ma bryły, z którą można wykonać tę operację” albo nic nie robić.

## 0.5.117
- Wzór dopasowany do powierzchni (tekstura, generator pojemników, wentylacja): plaster miodu liczył powtórzenia z rozstawu kwadratowego, a jego prawdziwe kroki to 0,87 i 0,75 wielkości - przez to wzór nie zgadzał się na szwie walca ani przy krawędziach. Teraz liczba kolumn na obwodzie jest całkowita (bez przerwy na szwie), skrajne rzędy leżą równo przy marginesie (także przy marginesie 0), a sześciokąty zostają foremne. Margines nie jest mniejszy niż 0,1 mm (elementy nie dotykają krawędzi).
- Wentylacja: regularny układ w prostokątnym obszarze (płaska ściana albo pełny walec) jest dopasowywany do marginesu / krawędzi, a na walcu z marginesem 0 - do obwodu; rozstaw nie spada poniżej mostka.
- Wyciąganie obrysów konturów obrazu: kontury o odwrotnym kierunku obiegu dawały „Operacja nie utworzyła zamkniętej bryły” - bryła o ujemnej objętości jest teraz odwracana.

## 0.5.118
- Wycinanie / wyciąganie konturów z obrazu (np. kwiat z wklejonego obrazu w wieczku pojemnika): kontury z setkami biegunów B-spline dawały operację Boolean, która zużywała kilka GB pamięci i kończyła się awarią albo błędnym wynikiem (całkowanie objętości po takich ścianach bywało błędne o kilkadziesiąt procent). Narzędzia z takich konturów są teraz budowane jako łamane o odchyłce 0,005 mm, a pył z trasowania (obszary < 0,02 mm²) jest pomijany. Wieczko z kwiatem wycina się w kilkadziesiąt sekund (wyspy konturu zostają osobnymi częściami, jak w szablonie).
- Tekstura w generatorze pojemników: cięcie skóry walca sprawdzało poprawność dwa razy (po ok. 17 s każde) - zostaje jedna kontrola wyniku. Przy teksturze program od razu informuje, że liczenie potrwa dłużej.
- Ofset połączonego szkicu (Połącz szkice): ofset liczy się dla całych obszarów - obrys zewnętrzny rośnie, otwory (wnętrza liter, okręgi w kształcie) maleją, a kształty zachodzące na siebie albo stykające się dają jeden wspólny obrys; wynik jest jednym szkicem. Okręgi i łuki z przesuniętej płaszczyzny dostawały ofset przesunięty obok kształtu (położenie liczone dwa razy) - teraz ofset otacza kształt. Dotyczy też połączonego tekstu.

## 0.5.119
- Ofset połączonego szkicu / tekstu na zewnątrz: obszary, które po odsunięciu się stykają albo nakładają (np. litery napisu), dają jeden wspólny obrys, a nie osobny obrys na każdą literę.

## 0.5.120
- Wycinanie z konturów obrazu: narzędzia z ciężkich krzywych są próbkowane z odchyłką 0,01 mm (było 0,005), a bardzo gęste łamane (setki odcinków) upraszczane do tej samej tolerancji - mniej ścian, krótsze Boolean (wieczko z kwiatem: ok. 30 s zamiast ok. 50 s). Uproszczenie, które zmieniłoby pole obszaru albo dało niepoprawną ścianę, jest cofane.
- Ofset połączonego szkicu: gdy ofset całego obszaru zawiedzie (trudny kształt, np. litery z niektórych czcionek), program próbuje drugiego i trzeciego sposobu (znak z próbnego odsunięcia, potem każdy obrys osobno) zamiast kończyć komunikatem o błędzie.

## 0.5.121
- Ofset połączonego szkicu: jeśli liczenie obszarami zawiedzie na trudnym kształcie (np. litery z niektórych czcionek Windows), program wraca do dawnego liczenia po obrysach i scala nakładające się wyniki w jeden obrys - nigdy nie kończy się gorzej niż wcześniej.

## 0.5.122
- Wyciąganie obszarów ze szkiców po przycięciu Nożyczkami (np. napis z ofsetem): krawędź kończąca się w środku obszaru dawała „Cannot build face(s): inner wire is not closed” i operacja się nie udawała. Niedomknięte „otwory” są teraz pomijane, a obszar powstaje z pozostałych (poprawnych) obrysów.

## 0.5.123
- Ofset napisów i innych kształtów z krzywych (litery po „Połącz szkice”): dla większości czcionek OCCT zwracał pusty albo nieważny wynik i ofset od ok. 2 mm kończył się komunikatem „Nie udało się odsunąć kształtu”. Ofset liczy się teraz pewniej: krzywe liter zamieniane na drobną łamaną, zewnętrzny obrys i każdy otwór odsuwane osobno, wynik sprawdzany (żaden punkt nie wchodzi w kształt), zamykające się szczeliny naprawiane, a w razie potrzeby liczenie po trochu z zaokrąglonymi narożnikami.
- Litery odsunięte tak, że się stykają, dają jeden wspólny obrys; otwory (w a, e, d, R…) zanikają, gdy ofset jest większy niż ich szerokość. Łączenie obszarów przez bryły zamiast Fuse na samych ścianach (litery w jednym wierszu mają wspólną linię podstawy, co wcześniej dawało nieważny wynik).
- Sprawdzone na „Radek” i kilku innych napisach w 11 czcionkach (zwykłych i pogrubionych) dla ofsetów od −0,4 do 5 mm.

## 0.5.124
- Szybsze przeliczanie historii (plik „Breloki_Urodziny”: 63 kroki, ok. 42 s → ok. 28 s): obwiednie i objętości brył liczone raz na kształt (zamiast wielokrotnie), szybsze, nieco luźniejsze obwiednie w indeksach ścian i krawędzi, a analiza drobnych krawędzi przy fazowaniu i zaokrąglaniu zapamiętywana. Wyniki geometrii bez zmian.

## 0.5.125
- Instalator dla Windows (RCCAD-Desktop-Setup.exe): instalacja na koncie użytkownika bez uprawnień administratora, skrót w menu Start (opcjonalnie na pulpicie), wpis w „Aplikacje i funkcje” i odinstalowanie. Wersja przenośna (ZIP) nadal jest dostępna.

## 0.5.126
- Raport wydajności: przycisk „Raport z dziennika operacji…” w oknie Plik → Wydajność… zapisuje `raport-wydajnosci.md` obok dziennika (`%LOCALAPPDATA%\RCCAD`) i go otwiera: gdzie ucieka czas (według łącznego czasu operacji i podglądów), 25 najwolniejszych operacji ze sceną i pamięcią, zacięcia okna, wolne klatki widoku, zadania w tle, czas uruchamiania. Ten sam raport z wiersza poleceń: `python -m rccad.perfreport [folder]`.
- Dziennik zapisuje więcej: linię o sprzęcie i karcie graficznej, zacięcia okna dłuższe niż 0,25 s (z ostatnią czynnością przed nimi), wolne klatki widoku (> 50 ms) oraz ofset (czas liczenia w wątku okna).
- Ofset szkicu: zatwierdzenie używa wyniku policzonego już w podglądzie, zamiast liczyć go drugi raz (przy połączonym napisie to połowa czasu).

## 0.5.127
- Podejrzenie przyczyny nagłych zamknięć programu (Windows 0xc0000374, uszkodzenie sterty): wynik wyciągnięcia/zmiany liczony „na zapas” w wątku, gdy okno dalej używa tych samych kształtów OCCT. Awaria w `crash.log` zbiega się co do sekundy z końcem takiego zadania. Liczenie na zapas jest wyłączone (Zastosuj liczy wynik jak zwykle, może być wolniejsze przy ciężkich operacjach). Włączenie do testów: `RCCAD_SPECULATE=1`.

## 0.5.128
- Obrys konturów z obrazu (miękki, domyślny): punkty kontrolne rozmieszczane „jak przy ręcznym rysowaniu” – gęsto na zakrętach, rzadko na prostych i łagodnych łukach – zamiast równomiernego próbkowania. Krzywa przez nie jest sprawdzana (bez samoprzecięć, odchyłka od konturu ograniczona, mniejsza dla małych kształtów); grupa konturu z otworami, której krzywe by się przecięły, wraca do gęstszego próbkowania.
- Na obrysie Stitcha (44 kontury): 2 razy mniej punktów, wyciągnięcie ok. 5 razy szybsze (19 s → 3,4 s w piaskownicy), kształt wierny.

## 0.5.129
- Poprawka 0.5.128: sprawdzanie krzywych obrysu obrazu próbkowało je wolną metodą (długość łuku), przez co sam obrys trwał ok. 100 s zamiast ok. 3 s. Teraz próbkowanie po parametrze krzywej – czas obrysu jak przed zmianą.
