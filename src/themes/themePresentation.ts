import bladesCover from "../assets/blades-cover.jpg";
import cromoCover from "../assets/cromo-cover.jpg";
import dekoCover from "../assets/deko-cover.jpg";
import duoCover from "../assets/duo-cover.jpg";
import eclipseCover from "../assets/eclipse-cover.jpg";
import hooandeeCover from "../assets/hooandee-cover.jpg";
import loboBlancoCover from "../assets/lobo-blanco-cover.jpg";
import loopCover from "../assets/loop-cover.jpg";
import luminousAtlasCover from "../assets/luminous-atlas-cover.jpg";
import neonCover from "../assets/neon-cover.jpg";
import terciopeloCover from "../assets/terciopelo-cover.jpg";
import vaporCover from "../assets/vapor-cover.jpg";
import vidaCover from "../assets/vida-cover.jpg";
import type { Lang } from "../i18n/languages";
import { localizePublishedText, type PublishedThemeRelease } from "./remotePublication";

// Each Hooandee theme's cover, short line and description in every language Panel speaks, all in one place. The
// published catalog and early list carry es/en/it only (older Panels reject extra keys): there they are the fallback
// for those Panels and for themes that are not Hooandee's. Keep the three in step with the theme's registry entry.
interface ThemePresentation {
  cssLoaderName: string;
  cover: string;
  // Anchor a cropped preview vertically (0–100), or keep the entire height of a horizontal strip.
  previewFraming?: number | "fit-height";
  wrapTagline?: boolean;
  tagline: Readonly<Record<Lang, string>>;
  description: Readonly<Record<Lang, string>>;
}

const PRESENTATIONS: Readonly<Record<string, ThemePresentation>> = {
  "hooandee-cromo": {
    cssLoaderName: "Hooandee Cromo",
    cover: cromoCover,
    previewFraming: "fit-height",
    wrapTagline: true,
    tagline: {
      es: "Tema de estilo cinético pensado en una rápida navegación sin distracciones.",
      en: "A kinetic theme for fast, distraction-free navigation.",
      it: "Un tema dallo stile cinetico per navigare in fretta e senza distrazioni.",
      de: "Ein kinetisches Design für schnelle Navigation ohne Ablenkung.",
      "pt-BR": "Um tema de estilo cinético para navegar rápido e sem distrações.",
      fr: "Un thème au style cinétique pour naviguer vite et sans distractions.",
    },
    description: {
      es: "Recorre las carátulas en Inicio. Pulsa A para jugar o instalar y X para ver los logros, las capturas y la actividad del juego.",
      en: "Browse game covers on Home. Press A to play or install and X to see achievements, screenshots and game activity.",
      it: "Sfoglia le copertine nella schermata iniziale. Premi A per giocare o installare e X per vedere achievement, screenshot e attività di gioco.",
      de: "Blättere auf der Startseite durch deine Spielecover. Drücke A zum Spielen oder Installieren und X für Errungenschaften, Screenshots und Spielaktivitäten.",
      "pt-BR": "Navegue pelas capas na tela inicial. Pressione A para jogar ou instalar e X para ver conquistas, capturas de tela e atividades do jogo.",
      fr: "Parcourez les jaquettes sur l’accueil. Appuyez sur A pour jouer ou installer et sur X pour voir les succès, les captures d’écran et l’activité du jeu.",
    },
  },
  "hooandee-blades": {
    cssLoaderName: "Hooandee Blades",
    cover: bladesCover,
    previewFraming: 7,
    tagline: {
      es: "Revive el espíritu de Xbox 360",
      en: "Relive the spirit of the Xbox 360",
      it: "Rivivi lo spirito di Xbox 360",
      de: "Erlebe den Geist der Xbox 360 neu",
      "pt-BR": "Reviva o espírito do Xbox 360",
      fr: "Revivez l'esprit de la Xbox 360",
      ru: "Вспомни дух Xbox 360",
    },
    description: {
      es: "Hojas, colores y el mismo gusto de siempre. Así se veía Xbox 360, ahora con tus juegos.",
      en: "The blades, the colours and that same old feel. This is how the Xbox 360 looked, now with your games.",
      it: "Lame, colori e lo stesso gusto di sempre. Così era Xbox 360, ora con i tuoi giochi.",
      de: "Blades, Farben und dasselbe Gefühl wie damals. So sah die Xbox 360 aus, jetzt mit deinen Spielen.",
      "pt-BR": "Lâminas, cores e o mesmo gostinho de sempre. Assim era o Xbox 360, agora com os seus jogos.",
      fr: "Des lames, des couleurs et le même plaisir qu'avant. Voilà à quoi ressemblait la Xbox 360, maintenant avec vos jeux.",
      ru: "Лезвия, цвета и то самое ощущение. Так выглядела Xbox 360, теперь с твоими играми.",
    },
  },
  "hooandee-vida": {
    cssLoaderName: "Hooandee Vida",
    cover: vidaCover,
    tagline: {
      es: "Un launcher con todo el espíritu de PS Vita",
      en: "A launcher with all the spirit of the PS Vita",
      it: "Un launcher con tutto lo spirito di PS Vita",
      de: "Ein Launcher mit dem Geist der PS Vita",
      "pt-BR": "Um launcher com todo o espírito do PS Vita",
      fr: "Un launcher avec tout l'esprit de la PS Vita",
      ru: "Лаунчер в духе PS Vita",
    },
    description: {
      es: "Un launcher con todo el espíritu de PS Vita: tus juegos flotan como burbujas de cristal, con Amigos, Trofeos, música y sonidos propios.",
      en: "A launcher with all the spirit of the PS Vita: your games float as glass bubbles, with its own Friends, Trophies, music and sounds.",
      it: "Un launcher con tutto lo spirito di PS Vita: i tuoi giochi fluttuano come bolle di vetro, con Amici, Trofei, musica e suoni propri.",
      de: "Ein Launcher mit dem ganzen Geist der PS Vita: Deine Spiele schweben als Glasblasen, mit eigenen Freunden, Trophäen, Musik und Sounds.",
      "pt-BR": "Um launcher com todo o espírito do PS Vita: seus jogos flutuam como bolhas de vidro, com Amigos, Troféus, música e sons próprios.",
      fr: "Un launcher avec tout l'esprit de la PS Vita : vos jeux flottent comme des bulles de verre, avec ses propres Amis, Trophées, musique et sons.",
      ru: "Лаунчер в духе PS Vita: игры парят стеклянными пузырями, со своими Друзьями, Трофеями, музыкой и звуками.",
    },
  },
  "hooandee-duo": {
    cssLoaderName: "Hooandee Duo",
    cover: duoCover,
    tagline: {
      es: "Tu Inicio de consola, con dock y sonidos",
      en: "A console home with a dock and sounds",
      it: "Una home da console, con dock e suoni",
      de: "Konsolen-Startseite mit Dock und Sounds",
      "pt-BR": "Início de console, com dock e sons",
      fr: "Un accueil façon console, avec dock et sons",
      ru: "Консольная главная с доком и звуками",
    },
    description: {
      es: "Duo es un tema inspirado en una de las consolas más queridas, con acceso directo a tus juegos, sonidos propios y una experiencia de lo más divertida.",
      en: "Duo is a theme inspired by one of the most beloved consoles, with quick access to your games, its own sounds and a really fun experience.",
      it: "Duo è un tema ispirato a una delle console più amate, con accesso diretto ai tuoi giochi, suoni propri e un'esperienza davvero divertente.",
      de: "Duo ist ein Theme, inspiriert von einer der beliebtesten Konsolen, mit direktem Zugriff auf deine Spiele, eigenen Sounds und einem richtig unterhaltsamen Erlebnis.",
      "pt-BR": "Duo é um tema inspirado em um dos consoles mais queridos, com acesso direto aos seus jogos, sons próprios e uma experiência muito divertida.",
      fr: "Duo est un thème inspiré de l'une des consoles les plus appréciées, avec un accès direct à vos jeux, des sons bien à lui et une expérience vraiment amusante.",
      ru: "Duo вдохновлена одной из самых любимых консолей: быстрый доступ к играм, собственные звуки и очень весёлый опыт.",
    },
  },
  "hooandee-gallery": {
    cssLoaderName: "Hooandee Gallery",
    cover: hooandeeCover,
    tagline: {
      es: "Steam en cristal, claro u oscuro",
      en: "Steam in glass, light or dark",
      it: "Steam in vetro, chiaro o scuro",
      de: "Steam aus Glas, hell oder dunkel",
      "pt-BR": "Steam em vidro, claro ou escuro",
      fr: "Steam en verre, clair ou sombre",
      ru: "Steam как стекло, светлый или тёмный",
    },
    description: {
      es: "Mi primer tema. Una versión más elegante de Steam inspirada en el cristal y las transparencias, con capas translúcidas y detalles sutiles que aportan profundidad sin perder claridad.",
      en: "My first theme. A more elegant take on Steam inspired by glass and transparency, with translucent layers and subtle details that add depth without sacrificing clarity.",
      it: "Il mio primo tema. Una versione più elegante di Steam ispirata al vetro e alle trasparenze, con strati traslucidi e dettagli discreti che aggiungono profondità senza rinunciare alla chiarezza.",
      de: "Mein erstes Theme. Eine elegantere Version von Steam, inspiriert von Glas und Transparenz, mit durchscheinenden Ebenen und dezenten Details, die Tiefe geben, ohne an Klarheit zu verlieren.",
      "pt-BR": "Meu primeiro tema. Uma versão mais elegante do Steam inspirada no vidro e nas transparências, com camadas translúcidas e detalhes sutis que dão profundidade sem perder a clareza.",
      fr: "Mon premier thème. Une version plus élégante de Steam, inspirée du verre et de la transparence, avec des couches translucides et des détails discrets qui apportent de la profondeur sans rien perdre en lisibilité.",
      ru: "Моя первая тема. Более элегантный Steam, вдохновлённый стеклом и прозрачностью: полупрозрачные слои и тонкие детали добавляют глубины, не теряя ясности.",
    },
  },
  "hooandee-luminous-atlas": {
    cssLoaderName: "Hooandee Luminous Atlas",
    cover: luminousAtlasCover,
    tagline: {
      es: "Los menús de mapa de un RPG táctico",
      en: "The map menus of a tactics RPG",
      it: "I menu mappa di un GDR tattico",
      de: "Die Kartenmenüs eines Taktik-RPGs",
      "pt-BR": "Os menus de mapa de um RPG tático",
      fr: "Les menus de carte d'un RPG tactique",
      ru: "Меню карт тактической RPG",
    },
    description: {
      es: "Un tema táctico inspirado en los menús de atlas y mapas de los RPG de estrategia. Pergamino verde oscuro, tinta marfil y marcos de latón, con portadas personalizables, menú de acceso rápido y elementos dinámicos.",
      en: "A tactical theme inspired by the atlas and map menus of strategy RPGs. Dark green parchment, ivory ink and brass frames, with customizable covers, a quick access menu and dynamic elements.",
      it: "Un tema tattico ispirato ai menu da atlante e mappa dei giochi di ruolo strategici. Pergamena verde scura, inchiostro avorio e cornici d'ottone, con copertine personalizzabili, menu di accesso rapido ed elementi dinamici.",
      de: "Ein taktisches Theme, inspiriert von den Atlas- und Kartenmenüs strategischer Rollenspiele. Dunkelgrünes Pergament, elfenbeinfarbene Tinte und Messingrahmen, mit anpassbaren Covern, einem Schnellzugriffsmenü und dynamischen Elementen.",
      "pt-BR": "Um tema tático inspirado nos menus de atlas e mapas dos RPGs de estratégia. Pergaminho verde-escuro, tinta marfim e molduras de latão, com capas personalizáveis, menu de acesso rápido e elementos dinâmicos.",
      fr: "Un thème tactique inspiré des menus d'atlas et de cartes des RPG de stratégie. Parchemin vert foncé, encre ivoire et cadres en laiton, avec des jaquettes personnalisables, un menu d'accès rapide et des éléments dynamiques.",
      ru: "Тактическая тема по мотивам меню атласов и карт стратегических RPG. Тёмно-зелёный пергамент, чернила цвета слоновой кости и латунные рамки, настраиваемые обложки, меню быстрого доступа и живые элементы.",
    },
  },
  "hooandee-eclipse": {
    cssLoaderName: "Hooandee Eclipse",
    cover: eclipseCover,
    tagline: {
      es: "Tus juegos como planetas, pensado para OLED",
      en: "Your games as planets, made for OLED",
      it: "I tuoi giochi come pianeti, pensato per OLED",
      de: "Deine Spiele als Planeten, für OLED gemacht",
      "pt-BR": "Seus jogos como planetas, feito para OLED",
      fr: "Vos jeux en planètes, pensé pour l'OLED",
      ru: "Твои игры как планеты, для OLED",
    },
    description: {
      es: "Un tema inspirado en el espacio y los eclipses. Tus juegos se convierten en planetas sobre un fondo negro de verdad, con estrellas y un brillo suave en lo que tienes seleccionado. Pensado para pantallas OLED, que es donde más luce.",
      en: "A theme inspired by space and eclipses. Your games become planets over a truly black background, with stars and a soft glow on whatever you have selected. Made for OLED screens, which is where it looks its best.",
      it: "Un tema ispirato allo spazio e alle eclissi. I tuoi giochi diventano pianeti su uno sfondo nero davvero, con le stelle e un bagliore leggero su ciò che hai selezionato. Pensato per gli schermi OLED, dove rende al meglio.",
      de: "Ein Theme, inspiriert vom Weltall und von Sonnenfinsternissen. Deine Spiele werden zu Planeten auf einem wirklich schwarzen Hintergrund, mit Sternen und einem sanften Leuchten auf dem, was du gerade ausgewählt hast. Gemacht für OLED-Bildschirme, denn dort kommt es am besten zur Geltung.",
      "pt-BR": "Um tema inspirado no espaço e nos eclipses. Seus jogos viram planetas sobre um fundo preto de verdade, com estrelas e um brilho suave no que você tem selecionado. Feito para telas OLED, que é onde ele fica mais bonito.",
      fr: "Un thème inspiré de l'espace et des éclipses. Vos jeux deviennent des planètes sur un fond vraiment noir, avec des étoiles et une douce lueur sur ce que vous avez sélectionné. Pensé pour les écrans OLED, car c'est là qu'il rend le mieux.",
      ru: "Тема, вдохновлённая космосом и затмениями. Твои игры становятся планетами на по-настоящему чёрном фоне, со звёздами и мягким свечением выбранного. Создана для OLED-экранов, где раскрывается лучше всего.",
    },
  },
  "hooandee-loop": {
    cssLoaderName: "Hooandee Loop",
    cover: loopCover,
    tagline: {
      es: "Tus portadas, enormes y en 3D",
      en: "Your covers, huge and in 3D",
      it: "Le tue copertine, enormi e in 3D",
      de: "Deine Cover, riesig und in 3D",
      "pt-BR": "Suas capas, enormes e em 3D",
      fr: "Vos jaquettes, immenses et en 3D",
      ru: "Твои обложки, огромные и в 3D",
    },
    description: {
      es: "Tus portadas, enormes y en 3D. Giran con suavidad sobre un suelo de cristal oscuro que las refleja, con el logo delante, el fondo del juego detrás y su ficha en cuanto te paras. A para jugar.",
      en: "Your covers, huge and in 3D. They glide over a dark glass floor that reflects them, with the logo in front, the game's art behind and its details as soon as you stop. Press A to play.",
      it: "Le tue copertine, enormi e in 3D. Scorrono morbide su un pavimento di vetro scuro che le riflette, con il logo davanti, l'arte del gioco dietro e la sua scheda appena ti fermi. Premi A per giocare.",
      de: "Deine Cover, riesig und in 3D. Sie gleiten über einen dunklen Glasboden, der sie spiegelt, mit dem Logo davor, dem Artwork des Spiels dahinter und seinen Details, sobald du anhältst. Drück A zum Spielen.",
      "pt-BR": "Suas capas, enormes e em 3D. Elas deslizam sobre um piso de vidro escuro que as reflete, com o logo na frente, a arte do jogo atrás e a ficha dele assim que você para. Aperte A para jogar.",
      fr: "Vos jaquettes, immenses et en 3D. Elles glissent sur un sol de verre sombre qui les reflète, avec le logo devant, l'illustration du jeu derrière et sa fiche dès que vous vous arrêtez. Appuyez sur A pour jouer.",
      ru: "Твои обложки, огромные и в 3D. Они скользят по тёмному стеклянному полу, который их отражает: логотип спереди, арт игры сзади, а карточка появляется, как только остановишься. Нажми A, чтобы играть.",
    },
  },
  "hooandee-terciopelo": {
    cssLoaderName: "Hooandee Terciopelo",
    cover: terciopeloCover,
    tagline: {
      es: "Un teclado de terciopelo con sonido de máquina de escribir",
      en: "A velvet keyboard that sounds like a typewriter",
      it: "Una tastiera di velluto con il suono di una macchina da scrivere",
      de: "Eine Samttastatur mit dem Klang einer Schreibmaschine",
      "pt-BR": "Um teclado de veludo com som de máquina de escrever",
      fr: "Un clavier de velours au son de machine à écrire",
      ru: "Бархатная клавиатура со звуком машинки",
    },
    description: {
      es: "Un teclado de terciopelo negro con letras en champán y el sonido de una máquina de escribir. Cada tecla se hunde al pulsarla y suelta un poco de polvo dorado.",
      en: "A black velvet keyboard with champagne legends and the sound of a typewriter. Every key sinks when pressed and lets out a little golden dust.",
      it: "Una tastiera di velluto nero con lettere color champagne e il suono di una macchina da scrivere. Ogni tasto affonda quando lo premi e rilascia un po' di polvere dorata.",
      de: "Eine Tastatur aus schwarzem Samt mit champagnerfarbenen Zeichen und dem Klang einer Schreibmaschine. Jede Taste sinkt beim Drücken ein und lässt ein wenig goldenen Staub frei.",
      "pt-BR": "Um teclado de veludo preto com letras cor de champanhe e o som de uma máquina de escrever. Cada tecla afunda ao ser pressionada e solta um pouco de poeira dourada.",
      fr: "Un clavier de velours noir aux lettres couleur champagne, avec le son d'une machine à écrire. Chaque touche s'enfonce quand on l'appuie et laisse échapper un peu de poussière dorée.",
      ru: "Клавиатура из чёрного бархата с буквами цвета шампанского и звуком пишущей машинки. Каждая клавиша проседает при нажатии и выпускает немного золотой пыли.",
    },
  },
  "hooandee-lobo-blanco": {
    cssLoaderName: "Hooandee Lobo Blanco",
    cover: loboBlancoCover,
    tagline: {
      es: "Teclas plateadas, runas rojo sangre y un medallón de lobo",
      en: "Silver keys, blood-red runes and a wolf medallion",
      it: "Tasti argentati, rune rosso sangue e un medaglione a forma di lupo",
      de: "Silberne Tasten, blutrote Runen und ein Wolfsmedaillon",
      "pt-BR": "Teclas prateadas, runas vermelho-sangue e um medalhão de lobo",
      fr: "Des touches argentées, des runes rouge sang et un médaillon de loup",
      ru: "Серебряные клавиши, руны и медальон волка",
    },
    description: {
      es: "Teclas plateadas de felpa, teclas especiales rojo sangre con su propia runa y un medallón de lobo. Cada pulsación suena a metal y las runas se encienden al tocarlas.",
      en: "Plush silver keys, blood-red special keys with their own rune and a wolf medallion. Every press rings like metal and the runes light up when touched.",
      it: "Tasti argentati in peluche, tasti speciali rosso sangue con la loro runa e un medaglione a forma di lupo. Ogni pressione suona come metallo e le rune si accendono al tocco.",
      de: "Silberne Plüschtasten, blutrote Sondertasten mit eigener Rune und ein Wolfsmedaillon. Jeder Druck klingt nach Metall, und die Runen leuchten bei Berührung auf.",
      "pt-BR": "Teclas prateadas de pelúcia, teclas especiais vermelho-sangue com sua própria runa e um medalhão de lobo. Cada toque soa como metal e as runas se acendem ao serem tocadas.",
      fr: "Des touches argentées en peluche, des touches spéciales rouge sang avec leur propre rune et un médaillon de loup. Chaque pression sonne comme du métal et les runes s'allument au toucher.",
      ru: "Плюшевые серебряные клавиши, особые клавиши цвета крови со своей руной и медальон волка. Каждое нажатие звучит как металл, а руны загораются от прикосновения.",
    },
  },
  "hooandee-neon": {
    cssLoaderName: "Hooandee Neon",
    cover: neonCover,
    tagline: {
      es: "Teclado cyberpunk con tres estilos y ocho acentos",
      en: "Cyberpunk keyboard with three styles and eight accents",
      it: "Tastiera cyberpunk con tre stili e otto accenti",
      de: "Cyberpunk-Tastatur mit drei Stilen und acht Akzenten",
      "pt-BR": "Teclado cyberpunk com três estilos e oito destaques",
      fr: "Clavier cyberpunk avec trois styles et huit accents",
      ru: "Киберпанк-клавиатура с тремя стилями и восемью акцентами",
    },
    description: {
      es: "Teclado en pantalla de estilo cyberpunk. Estilo: Rótulo, Retícula y Chasis. Acento: Sirena (azul y rojo), Ácido (magenta y lima), Ocaso (ámbar y violeta), Jade (menta y rosa), Tormenta (violeta y cian), Brasa (naranja y turquesa), Dragón (oro y carmesí) y Glaciar (hielo y blanco). Opciones: Teclado vivo, Efectos al pulsar y Sonido (Apagado, Suave o Normal).",
      en: "Cyberpunk-style on-screen keyboard. Style: Neon sign, Reticle and Chassis. Accent: Siren (blue and red), Acid (magenta and lime), Dusk (amber and violet), Jade (mint and pink), Storm (violet and cyan), Ember (orange and teal), Dragon (gold and crimson) and Glacier (ice and white). Options: Living keyboard, Press effects and Sound (Off, Soft or Normal).",
      it: "Tastiera su schermo in stile cyberpunk. Stile: Insegna, Reticolo e Telaio. Accento: Sirena (blu e rosso), Acido (magenta e lime), Tramonto (ambra e viola), Giada (menta e rosa), Tempesta (viola e ciano), Brace (arancio e turchese), Drago (oro e cremisi) e Ghiacciaio (ghiaccio e bianco). Opzioni: Tastiera viva, Effetti alla pressione e Suono (Spento, Leggero o Normale).",
      de: "Bildschirmtastatur im Cyberpunk-Stil. Stil: Leuchtschrift, Fadenkreuz und Chassis. Akzent: Sirene (Blau und Rot), Säure (Magenta und Limette), Abendrot (Bernstein und Violett), Jade (Minze und Rosa), Sturm (Violett und Cyan), Glut (Orange und Türkis), Drache (Gold und Karmesin) und Gletscher (Eis und Weiß). Optionen: Lebendige Tastatur, Effekte beim Drücken und Klang (Aus, Leise oder Normal).",
      "pt-BR": "Teclado na tela em estilo cyberpunk. Estilo: Letreiro, Retícula e Chassi. Destaque: Sirene (azul e vermelho), Ácido (magenta e lima), Ocaso (âmbar e violeta), Jade (menta e rosa), Tempestade (violeta e ciano), Brasa (laranja e turquesa), Dragão (ouro e carmesim) e Geleira (gelo e branco). Opções: Teclado vivo, Efeitos ao tocar e Som (Desligado, Suave ou Normal).",
      fr: "Clavier à l'écran de style cyberpunk. Style: Enseigne, Réticule et Châssis. Accent: Sirène (bleu et rouge), Acide (magenta et citron vert), Crépuscule (ambre et violet), Jade (menthe et rose), Orage (violet et cyan), Braise (orange et turquoise), Dragon (or et cramoisi) et Glacier (glace et blanc). Options: Clavier vivant, Effets à l'appui et Son (Désactivé, Doux ou Normal).",
      ru: "Экранная клавиатура в стиле киберпанк. Стили: Неоновая вывеска, Прицел и Шасси. Акценты: Сирена (синий и красный), Кислота (маджента и лайм), Сумерки (янтарный и фиолетовый), Нефрит (мятный и розовый), Шторм (фиолетовый и циан), Уголь (оранжевый и бирюзовый), Дракон (золотой и багровый) и Ледник (ледяной и белый). Опции: живая клавиатура, эффекты нажатия и звук (Выкл., Тихий или Обычный).",
    },
  },
  "hooandee-vapor": {
    cssLoaderName: "Hooandee Vapor",
    cover: vaporCover,
    tagline: {
      es: "Teclado steampunk de latón con tres estilos y cuatro colores",
      en: "Brass steampunk keyboard with three styles and four colours",
      it: "Tastiera steampunk d'ottone con tre stili e quattro colori",
      de: "Steampunk-Tastatur aus Messing mit drei Stilen und vier Farben",
      "pt-BR": "Teclado steampunk de latão com três estilos e quatro cores",
      fr: "Clavier steampunk en laiton avec trois styles et quatre couleurs",
      ru: "Латунная стимпанк-клавиатура с тремя стилями и четырьмя цветами",
    },
    description: {
      es: "Teclado en pantalla de estilo steampunk con acabado de latón. Estilo: Plano y lacre, Caldera y Relojería. Colores: Lacre y esmalte, Cobre y pátina, Válvula y Imperial. Opciones: Efectos al pulsar y Sonido (Apagado, Suave o Normal).",
      en: "Steampunk-style on-screen keyboard with a brass finish. Style: Blueprint and wax, Boiler and Clockwork. Colours: Wax and enamel, Copper and patina, Valve and Imperial. Options: Press effects and Sound (Off, Soft or Normal).",
      it: "Tastiera su schermo in stile steampunk con finitura in ottone. Stile: Progetto e ceralacca, Caldaia e Orologeria. Colori: Ceralacca e smalto, Rame e patina, Valvola e Imperiale. Opzioni: Effetti alla pressione e Suono (Spento, Leggero o Normale).",
      de: "Bildschirmtastatur im Steampunk-Stil mit Messingoberfläche. Stil: Blaupause und Siegellack, Kessel und Uhrwerk. Farben: Siegellack und Emaille, Kupfer und Patina, Röhre und Kaiserlich. Optionen: Effekte beim Drücken und Klang (Aus, Leise oder Normal).",
      "pt-BR": "Teclado na tela em estilo steampunk com acabamento de latão. Estilo: Planta e lacre, Caldeira e Relojoaria. Cores: Lacre e esmalte, Cobre e pátina, Válvula e Imperial. Opções: Efeitos ao tocar e Som (Desligado, Suave ou Normal).",
      fr: "Clavier à l'écran de style steampunk avec finition en laiton. Style: Plan et cire, Chaudière et Horlogerie. Couleurs: Cire et émail, Cuivre et patine, Lampe et Impérial. Options: Effets à l'appui et Son (Désactivé, Doux ou Normal).",
      ru: "Экранная клавиатура в стиле стимпанк с латунной отделкой. Стили: Чертёж и сургуч, Котёл и Часовой механизм. Цвета: Сургуч и эмаль, Медь и патина, Клапан и Имперский. Опции: эффекты нажатия и звук (Выкл., Тихий или Обычный).",
    },
  },
  "hooandee-deko": {
    cssLoaderName: "Hooandee Deko",
    cover: dekoCover,
    tagline: {
      es: "Activa la skin DEX de Steam en el teclado",
      en: "Turns on Steam's DEX skin on the keyboard",
      it: "Attiva la skin DEX di Steam sulla tastiera",
      de: "Aktiviert den DEX-Skin von Steam auf der Tastatur",
      "pt-BR": "Ativa a skin DEX da Steam no teclado",
      fr: "Active le skin DEX de Steam sur le clavier",
      ru: "Включает скин DEX от Steam на клавиатуре",
    },
    description: {
      es: "Pone en el teclado en pantalla la skin DEX de Steam aunque tengas otra elegida. No tiene opciones.",
      en: "Puts Steam's DEX skin on the on-screen keyboard even if you have another one selected. It has no options.",
      it: "Mette sulla tastiera su schermo la skin DEX di Steam anche se ne hai scelta un'altra. Non ha opzioni.",
      de: "Setzt den DEX-Skin von Steam auf die Bildschirmtastatur, auch wenn du einen anderen gewählt hast. Es gibt keine Optionen.",
      "pt-BR": "Coloca no teclado na tela a skin DEX da Steam, mesmo que você tenha escolhido outra. Não tem opções.",
      fr: "Met le skin DEX de Steam sur le clavier à l'écran, même si tu en as choisi un autre. Il n'a aucune option.",
      ru: "Ставит на экранную клавиатуру скин DEX от Steam, даже если выбран другой. Опций нет.",
    },
  },
};

function presentationFor(release: PublishedThemeRelease): ThemePresentation | undefined {
  const entry = Object.prototype.hasOwnProperty.call(PRESENTATIONS, release.catalogId) ? PRESENTATIONS[release.catalogId] : undefined;
  return entry?.cssLoaderName === release.cssLoaderName ? entry : undefined;
}

export function themeCoverFor(release: PublishedThemeRelease): string | undefined {
  return presentationFor(release)?.cover;
}

export function themePreviewFramingFor(release: PublishedThemeRelease): number | "fit-height" {
  return presentationFor(release)?.previewFraming ?? 50;
}

export function themeDescriptionFor(release: PublishedThemeRelease, lang: Lang): string {
  return presentationFor(release)?.description[lang] ?? localizePublishedText(release.description, lang);
}

export function themeTaglineWraps(release: PublishedThemeRelease): boolean {
  return presentationFor(release)?.wrapTagline === true;
}

export function themeTaglineFor(release: PublishedThemeRelease, lang: Lang): string {
  return presentationFor(release)?.tagline[lang] ?? themeDescriptionFor(release, lang);
}
