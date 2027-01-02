# Changelog

## [0.124.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.123.0...panel-de-control-v0.124.0) (2027-01-02)

### Español

* Panel de Control ya reconoce la ROG Xbox Ally X20 y maneja su TDP, también en Windows. Para usar el Auto TDP necesitas una BIOS más nueva que la 303, porque con las anteriores la máquina no hace caso a los vatios.
* La Acer Predator Atlas 8 también entra en la lista, de momento como experimental. Tienes TDP y límite de carga. Los ventiladores y los botones extra tendrán que esperar a que Linux los soporte.
* Lossless Scaling vuelve a rendir como antes en pantallas sin HDR. Desde la 0.121.0 le quitaba FPS al juego cuando la gráfica iba al límite. Si ya lo usabas, no tienes que tocar nada.
* Si conectas la consola a una tele con HDR, o vuelves a una pantalla sin él, los juegos con Lossless Scaling se ajustan solos. Y el interruptor de HDR sale en la página del juego siempre que la pantalla lo admita.
* Lossless Scaling ya funciona en programas que abres fuera de Steam en equipos donde no llegaba a cargar.
* Muchos mods en RAR que antes no se podían abrir ahora se instalan sin problema. Si el archivo está dañado o tu equipo no puede con él, te dice por qué en vez de dejarlo a medias.
* Cuando Eclipse no acepta un archivo, el motivo se queda en pantalla para que puedas leerlo.
* Si eliges Global con un juego abierto, el juego pasa al TDP global de verdad. Antes solo cambiaba lo que veías. El perfil del juego no se borra y vuelve en cuanto eliges Juego.
* Si cambias los vatios y enseguida pasas de Global a Juego o sales de la sección, el cambio ya no se pierde.
* En las consolas ASUS, tu curva de ventilador se mantiene aunque cambie el perfil de energía. Y si pones el ventilador al 100 %, gira desde el principio en vez de quedarse parado hasta que la consola se calienta.
* El límite de carga aparece en más equipos. Si el tuyo no indica en qué porcentaje se para, también te lo dice.
* Panel de Control respeta el límite de carga que hayas puesto desde otro programa. Y si lo activas y cierras la sección al momento, se queda activado.
* Si asignas un botón a silenciar, ya funciona en el modo juego. Antes no hacía nada.
* Puedes grabar el atajo del HUD en consolas donde antes no detectaba ningún botón.
* La VRAM del HUD ya cuadra en gráficas integradas, porque suma la memoria que comparten con el sistema.
* Si los parámetros de lanzamiento tienen el comando del juego repetido, verás un botón Reparar que te enseña cómo van a quedar. Por culpa de eso, algunos juegos no dejaban cambiar ni quitar Mako o Lossless Scaling.
* El editor de parámetros ya no pisa lo que cambies en Steam mientras lo tienes abierto. Además, guarda aunque lo cierres enseguida y solo dice que ha guardado cuando es verdad.
* Si escribes algo que no es una librería en el campo de librerías, te avisa y guarda todo lo demás.
* El aspecto OLED, los ajustes de color predefinidos y el modo nativo se quedan puestos al elegirlos. Antes se quitaban solos a los 15 segundos.
* Si cambias el límite de FPS desde el menú de Steam, se queda como lo dejas. Antes volvía al valor anterior en un par de segundos.
* Los FPS, los Hz y el VRR que usas en la pantalla de la consola ya no se mezclan con los de la tele o el monitor.
* El Modo Descarga apaga la pantalla también cuando Steam no se entera de que has dejado la consola quieta. Si mueves el ratón, cuenta como que sigues ahí.
* Con el ecualizador puesto, el sonido ya no se queda en la salida de auriculares si no hay nada conectado. Al enchufarlos pasa a ellos, y al quitarlos vuelve a donde estaba.
* Cada salida de sonido recupera su volumen al quitar el ecualizador, sin subidas de golpe al 100 %.
* Las descargas de temas aguantan mejor cuando falla parte de la conexión con el servidor. Y si no hay internet, te enteras en segundos en vez de esperar varios minutos.
* Si un tema no se puede instalar o actualizar, el error se queda el tiempo suficiente para leerlo.
* Vincular tu cuenta funciona en más redes y móviles. Si el móvil te da problemas, ahora puedes entrar desde la propia consola.
* Los temas que solo están en Early ya aparecen en la lista. Y Crossbar estrena portada y descripción.
* Los temas van más fluidos al abrir una colección, la página de un juego o los Ajustes de Steam en Linux. Se nota más en los temas grandes.

### English

* Panel de Control now recognizes the ROG Xbox Ally X20 and manages its TDP, on Windows too. To use Auto TDP you need a BIOS newer than 303, because with older ones the device ignores the watts.
* The Acer Predator Atlas 8 joins the list as well, as experimental for now. You get TDP and charge limit. Fans and extra buttons will have to wait until Linux supports them.
* Lossless Scaling performs like it used to on screens without HDR. Since 0.121.0 it was taking FPS away from the game when the GPU was at its limit. If you were already using it, there is nothing to change.
* If you connect the console to an HDR TV, or go back to a screen without it, games with Lossless Scaling adjust on their own. And the HDR switch shows up on the game's page whenever the screen supports it.
* Lossless Scaling now works in programs you open outside Steam on devices where it did not load.
* Many RAR mods that could not be opened before now install fine. If the file is damaged or your device cannot handle it, you are told why instead of being left with half a mod.
* When Eclipse does not accept a file, the reason stays on screen so you can read it.
* If you choose Global with a game open, the game really moves to the global TDP. Before, only what you saw changed. The game's profile is not deleted and comes back as soon as you choose Game.
* If you change the watts and right away switch between Global and Game or leave the section, the change is no longer lost.
* On ASUS handhelds, your fan curve stays in place even if the power profile changes. And if you set the fan to 100%, it spins from the start instead of sitting still until the console warms up.
* The charge limit shows up on more devices. If yours does not say at what percentage it stops, you are told that too.
* Panel de Control respects a charge limit you set from another program. And if you turn it on and close the section right away, it stays on.
* If you assign a button to mute, it now works in game mode. Before, it did nothing.
* You can record the HUD shortcut on consoles where no button was detected before.
* The HUD's VRAM figure now adds up on integrated graphics, because it includes the memory they share with the system.
* If a game's launch options have its command repeated, you will see a Repair button that shows you how they will look. Because of that, some games would not let you change or remove Mako or Lossless Scaling.
* The launch options editor no longer overwrites what you change in Steam while you have it open. It also saves even if you close it right away, and only says it has saved when it really has.
* If you type something that is not a library in the libraries field, it warns you and saves everything else.
* The OLED look, the color presets and the native mode stay on when you pick them. Before, they went away on their own after 15 seconds.
* If you change the FPS limit from Steam's menu, it stays the way you leave it. Before, it went back to the old value within a couple of seconds.
* The FPS, Hz and VRR you use on the console's screen no longer get mixed up with those of your TV or monitor.
* Download Mode also turns the screen off when Steam does not notice you have left the console alone. If you move the mouse, it knows you are still there.
* With the equalizer on, sound no longer stays on the headphone output when nothing is connected. Plug them in and it moves to them, unplug them and it goes back to where it was.
* Each sound output gets its own volume back when you turn the equalizer off, with no sudden jumps to 100%.
* Theme downloads hold up better when part of the connection to the server fails. And if you have no internet, you find out in seconds instead of waiting several minutes.
* If a theme cannot be installed or updated, the error stays long enough to read it.
* Linking your account works on more networks and phones. If your phone gives you trouble, you can now sign in on the console itself.
* Themes that are only in Early now show up in the list. And Crossbar gets its own cover and description.
* Themes run more smoothly when you open a collection, a game's page or Steam's Settings on Linux. You will notice it most with large themes.

### Italiano

* Panel de Control ora riconosce la ROG Xbox Ally X20 e ne gestisce il TDP, anche su Windows. Per usare l'Auto TDP serve un BIOS più recente del 303, perché con quelli precedenti la console ignora i watt.
* Entra nella lista anche la Acer Predator Atlas 8, per ora come sperimentale. Hai TDP e limite di carica. Per le ventole e i pulsanti extra bisogna aspettare che Linux li supporti.
* Lossless Scaling torna a rendere come prima sugli schermi senza HDR. Dalla 0.121.0 toglieva FPS al gioco quando la scheda grafica era al limite. Se lo usavi già, non devi toccare nulla.
* Se colleghi la console a una TV con HDR, o torni a uno schermo che non ce l'ha, i giochi con Lossless Scaling si adattano da soli. E l'interruttore HDR appare nella pagina del gioco ogni volta che lo schermo lo supporta.
* Lossless Scaling ora funziona nei programmi che apri fuori da Steam sui dispositivi dove non si caricava.
* Molte mod in RAR che prima non si aprivano ora si installano senza problemi. Se il file è danneggiato o il tuo dispositivo non riesce a gestirlo, ti dice perché invece di lasciarlo a metà.
* Quando Eclipse non accetta un file, il motivo resta sullo schermo così puoi leggerlo.
* Se scegli Globale con un gioco aperto, il gioco passa davvero al TDP globale. Prima cambiava solo quello che vedevi. Il profilo del gioco non si cancella e torna appena scegli Gioco.
* Se cambi i watt e subito dopo passi da Globale a Gioco o esci dalla sezione, la modifica non si perde più.
* Sulle console ASUS, la tua curva delle ventole resta al suo posto anche se cambia il profilo energetico. E se metti la ventola al 100%, gira da subito invece di restare ferma finché la console non si scalda.
* Il limite di carica appare su più dispositivi. Se il tuo non indica a quale percentuale si ferma, ti viene detto.
* Panel de Control rispetta il limite di carica impostato da un altro programma. E se lo attivi e chiudi subito la sezione, resta attivo.
* Se assegni un pulsante per silenziare l'audio, ora funziona in modalità gioco. Prima non faceva nulla.
* Puoi registrare la scorciatoia dell'HUD su console dove prima non veniva rilevato nessun pulsante.
* La VRAM dell'HUD ora torna anche con la grafica integrata, perché include la memoria condivisa con il sistema.
* Se i parametri di avvio hanno il comando del gioco ripetuto, trovi un pulsante Ripara che ti mostra come resteranno. Per colpa di questo, alcuni giochi non lasciavano cambiare né togliere Mako o Lossless Scaling.
* L'editor dei parametri non sovrascrive più quello che cambi in Steam mentre è aperto. Inoltre salva anche se lo chiudi subito, e dice di aver salvato solo quando è vero.
* Se scrivi qualcosa che non è una libreria nel campo delle librerie, ti avvisa e salva tutto il resto.
* L'aspetto OLED, le impostazioni di colore predefinite e la modalità nativa restano attivi quando li scegli. Prima sparivano da soli dopo 15 secondi.
* Se cambi il limite di FPS dal menu di Steam, resta come lo lasci. Prima tornava al valore precedente in un paio di secondi.
* Gli FPS, gli Hz e il VRR che usi sullo schermo della console non si mescolano più con quelli della TV o del monitor.
* La Modalità download spegne lo schermo anche quando Steam non si accorge che hai lasciato ferma la console. Se muovi il mouse, capisce che sei ancora lì.
* Con l'equalizzatore attivo, l'audio non resta più sull'uscita delle cuffie se non c'è nulla di collegato. Quando le colleghi passa a loro, e quando le togli torna dov'era.
* Ogni uscita audio riprende il suo volume quando togli l'equalizzatore, senza salti improvvisi al 100%.
* I download dei temi reggono meglio quando una parte della connessione al server non funziona. E se non hai internet, lo scopri in pochi secondi invece di aspettare diversi minuti.
* Se un tema non si può installare o aggiornare, l'errore resta abbastanza a lungo da poterlo leggere.
* Collegare il tuo account funziona su più reti e telefoni. Se il telefono ti dà problemi, ora puoi accedere direttamente dalla console.
* I temi disponibili solo in Early ora compaiono nell'elenco. E Crossbar ha la sua copertina e la sua descrizione.
* I temi sono più fluidi quando apri una raccolta, la pagina di un gioco o le Impostazioni di Steam su Linux. Si nota di più con i temi grandi.

### Deutsch

* Panel de Control erkennt jetzt das ROG Xbox Ally X20 und steuert seine TDP, auch unter Windows. Für Auto-TDP brauchst du ein neueres BIOS als 303, denn mit älteren ignoriert das Gerät die Watt.
* Auch das Acer Predator Atlas 8 ist jetzt dabei, vorerst experimentell. Du bekommst TDP und Ladelimit. Lüfter und Zusatztasten müssen warten, bis Linux sie unterstützt.
* Lossless Scaling läuft auf Bildschirmen ohne HDR wieder so gut wie früher. Seit 0.121.0 kostete es das Spiel FPS, wenn die Grafikeinheit am Limit war. Wenn du es schon genutzt hast, musst du nichts ändern.
* Wenn du die Konsole an einen HDR-Fernseher anschließt oder zu einem Bildschirm ohne HDR zurückkehrst, stellen sich Spiele mit Lossless Scaling von selbst um. Und der HDR-Schalter erscheint auf der Seite des Spiels, sobald der Bildschirm es kann.
* Lossless Scaling funktioniert jetzt auch in Programmen, die du außerhalb von Steam öffnest, auf Geräten, auf denen es bisher nicht geladen wurde.
* Viele RAR-Mods, die sich vorher nicht öffnen ließen, werden jetzt problemlos installiert. Ist die Datei beschädigt oder kommt dein Gerät nicht damit klar, erfährst du den Grund, statt mit einer halben Mod dazustehen.
* Wenn Eclipse eine Datei nicht annimmt, bleibt der Grund auf dem Bildschirm, damit du ihn lesen kannst.
* Wählst du bei geöffnetem Spiel Global, wechselt das Spiel wirklich zur globalen TDP. Vorher änderte sich nur die Anzeige. Das Profil des Spiels wird nicht gelöscht und ist wieder da, sobald du Spiel wählst.
* Wenn du die Watt änderst und gleich danach zwischen Global und Spiel wechselst oder den Bereich verlässt, geht die Änderung nicht mehr verloren.
* Auf ASUS-Konsolen bleibt deine Lüfterkurve erhalten, auch wenn sich das Energieprofil ändert. Und wenn du den Lüfter auf 100 % stellst, dreht er sofort, statt stillzustehen, bis die Konsole warm wird.
* Das Ladelimit erscheint auf mehr Geräten. Wenn deins nicht angibt, bei wie viel Prozent es stoppt, wirst du auch darauf hingewiesen.
* Panel de Control respektiert ein Ladelimit, das du mit einem anderen Programm gesetzt hast. Und wenn du es einschaltest und den Bereich sofort schließt, bleibt es an.
* Wenn du eine Taste zum Stummschalten belegst, funktioniert sie jetzt auch im Spielmodus. Vorher passierte nichts.
* Du kannst den HUD-Kurzbefehl auf Konsolen aufnehmen, auf denen vorher keine Taste erkannt wurde.
* Die VRAM-Anzeige im HUD stimmt jetzt auch bei integrierter Grafik, weil sie den mit dem System geteilten Speicher mitzählt.
* Wenn in den Startoptionen der Befehl des Spiels mehrfach vorkommt, siehst du eine Taste Reparieren, die dir zeigt, wie sie danach aussehen. Deswegen ließen sich Mako oder Lossless Scaling bei manchen Spielen weder ändern noch entfernen.
* Der Editor für Startoptionen überschreibt nicht mehr, was du währenddessen in Steam änderst. Außerdem speichert er auch, wenn du ihn sofort schließt, und meldet das Speichern nur, wenn es wirklich geklappt hat.
* Wenn du im Feld für Bibliotheken etwas anderes eingibst, bekommst du einen Hinweis und alles andere wird gespeichert.
* Der OLED-Look, die Farbvorlagen und der native Modus bleiben an, wenn du sie auswählst. Vorher verschwanden sie nach 15 Sekunden von selbst.
* Wenn du das FPS-Limit im Steam-Menü änderst, bleibt es so, wie du es einstellst. Vorher sprang es nach ein paar Sekunden zurück.
* FPS, Hz und VRR für den Bildschirm der Konsole vermischen sich nicht mehr mit denen deines Fernsehers oder Monitors.
* Der Downloadmodus schaltet den Bildschirm auch dann aus, wenn Steam nicht merkt, dass du die Konsole weggelegt hast. Bewegst du die Maus, weiß er, dass du noch da bist.
* Bei aktivem Equalizer bleibt der Ton nicht mehr auf dem Kopfhörerausgang, wenn nichts angeschlossen ist. Steckst du Kopfhörer ein, wechselt er dorthin, ziehst du sie ab, geht er zurück.
* Jeder Audioausgang bekommt seine eigene Lautstärke zurück, wenn du den Equalizer ausschaltest, ohne plötzliche Sprünge auf 100 %.
* Theme-Downloads kommen besser damit klar, wenn ein Teil der Verbindung zum Server ausfällt. Und ohne Internet erfährst du es in Sekunden, statt mehrere Minuten zu warten.
* Wenn sich ein Theme nicht installieren oder aktualisieren lässt, bleibt der Fehler lange genug stehen, um ihn zu lesen.
* Das Verknüpfen deines Kontos klappt in mehr Netzen und auf mehr Handys. Wenn das Handy Probleme macht, kannst du dich jetzt direkt auf der Konsole anmelden.
* Themes, die es nur in Early gibt, erscheinen jetzt in der Liste. Und Crossbar bekommt ein eigenes Titelbild und eine Beschreibung.
* Themes laufen flüssiger, wenn du unter Linux eine Sammlung, eine Spielseite oder die Steam-Einstellungen öffnest. Am meisten merkst du es bei großen Themes.

### Português (Brasil)

* O Panel de Control já reconhece a ROG Xbox Ally X20 e controla o TDP dela, também no Windows. Para usar o Auto TDP você precisa de uma BIOS mais nova que a 303, porque com as anteriores o aparelho ignora os watts.
* A Acer Predator Atlas 8 também entra na lista, por enquanto como experimental. Você tem TDP e limite de carga. As ventoinhas e os botões extras vão ter que esperar o suporte do Linux.
* O Lossless Scaling volta a render como antes em telas sem HDR. Desde a 0.121.0 ele tirava FPS do jogo quando a placa de vídeo estava no limite. Se você já usava, não precisa mexer em nada.
* Se você conecta o console a uma TV com HDR, ou volta para uma tela sem ele, os jogos com Lossless Scaling se ajustam sozinhos. E o botão de HDR aparece na página do jogo sempre que a tela for compatível.
* O Lossless Scaling agora funciona em programas que você abre fora do Steam em aparelhos onde ele não carregava.
* Muitos mods em RAR que antes não abriam agora são instalados sem problema. Se o arquivo estiver danificado ou o seu aparelho não der conta dele, você fica sabendo o motivo em vez de ficar com um mod pela metade.
* Quando o Eclipse não aceita um arquivo, o motivo fica na tela para você poder ler.
* Se você escolhe Global com um jogo aberto, o jogo passa de verdade para o TDP global. Antes só mudava o que você via. O perfil do jogo não é apagado e volta assim que você escolhe Jogo.
* Se você muda os watts e logo em seguida troca entre Global e Jogo ou sai da seção, a mudança não se perde mais.
* Nos consoles ASUS, a sua curva das ventoinhas continua valendo mesmo que o perfil de energia mude. E se você coloca a ventoinha em 100%, ela gira desde o começo em vez de ficar parada até o console esquentar.
* O limite de carga aparece em mais aparelhos. Se o seu não informa em que porcentagem ele para, você também é avisado.
* O Panel de Control respeita o limite de carga que você definiu em outro programa. E se você o ativa e fecha a seção na hora, ele continua ativado.
* Se você configura um botão para silenciar, ele agora funciona no modo jogo. Antes não fazia nada.
* Você pode gravar o atalho do HUD em consoles onde antes nenhum botão era detectado.
* A VRAM do HUD agora bate em placas integradas, porque soma a memória que elas compartilham com o sistema.
* Se as opções de inicialização têm o comando do jogo repetido, você vê um botão Reparar que mostra como elas vão ficar. Por causa disso, alguns jogos não deixavam mudar nem remover o Mako ou o Lossless Scaling.
* O editor de opções de inicialização não passa mais por cima do que você muda no Steam enquanto ele está aberto. Além disso, salva mesmo que você feche logo em seguida e só diz que salvou quando é verdade.
* Se você digita algo que não é uma biblioteca no campo de bibliotecas, ele avisa e salva todo o resto.
* O visual OLED, as predefinições de cor e o modo nativo continuam ativos quando você os escolhe. Antes sumiam sozinhos depois de 15 segundos.
* Se você muda o limite de FPS no menu do Steam, ele fica do jeito que você deixou. Antes voltava ao valor anterior em poucos segundos.
* Os valores de FPS, Hz e VRR que você usa na tela do console não se misturam mais com os da TV ou do monitor.
* O Modo de download desliga a tela também quando o Steam não percebe que você largou o console. Se você mexe o mouse, ele entende que você ainda está ali.
* Com o equalizador ligado, o som não fica mais na saída de fones se não há nada conectado. Ao conectar os fones ele passa para eles, e ao tirar volta para onde estava.
* Cada saída de som recupera o próprio volume quando você desliga o equalizador, sem saltos repentinos para 100%.
* Os downloads de temas aguentam melhor quando parte da conexão com o servidor falha. E se você está sem internet, fica sabendo em segundos em vez de esperar vários minutos.
* Se um tema não pode ser instalado ou atualizado, o erro fica na tela tempo suficiente para ler.
* Vincular sua conta funciona em mais redes e celulares. Se o celular der problema, agora você pode entrar pelo próprio console.
* Os temas que só estão no Early agora aparecem na lista. E o Crossbar ganha capa e descrição próprias.
* Os temas ficam mais fluidos quando você abre uma coleção, a página de um jogo ou as Configurações do Steam no Linux. Dá para notar mais nos temas grandes.

### Français

* Panel de Control reconnaît maintenant la ROG Xbox Ally X20 et gère son TDP, aussi sous Windows. Pour utiliser l'Auto TDP, il te faut un BIOS plus récent que le 303, car avec les précédents la console ignore les watts.
* L'Acer Predator Atlas 8 rejoint aussi la liste, pour l'instant à titre expérimental. Tu as le TDP et la limite de charge. Pour les ventilateurs et les boutons supplémentaires, il faudra attendre que Linux les prenne en charge.
* Lossless Scaling retrouve ses performances d'avant sur les écrans sans HDR. Depuis la 0.121.0, il faisait perdre des FPS au jeu quand la carte graphique était à sa limite. Si tu l'utilisais déjà, tu n'as rien à changer.
* Si tu branches la console sur une télé HDR, ou si tu reviens à un écran sans HDR, les jeux avec Lossless Scaling s'adaptent tout seuls. Et l'interrupteur HDR apparaît sur la page du jeu dès que l'écran le permet.
* Lossless Scaling fonctionne maintenant dans les programmes que tu ouvres en dehors de Steam, sur des appareils où il ne se chargeait pas.
* Beaucoup de mods en RAR impossibles à ouvrir jusqu'ici s'installent maintenant sans problème. Si le fichier est abîmé ou si ton appareil ne peut pas le lire, tu sais pourquoi au lieu de te retrouver avec un mod à moitié installé.
* Quand Eclipse n'accepte pas un fichier, la raison reste à l'écran pour que tu puisses la lire.
* Si tu choisis Global avec un jeu ouvert, le jeu passe vraiment au TDP global. Avant, seul l'affichage changeait. Le profil du jeu n'est pas effacé et revient dès que tu choisis Jeu.
* Si tu changes les watts et que tu passes aussitôt de Global à Jeu ou que tu quittes la section, le changement n'est plus perdu.
* Sur les consoles ASUS, ta courbe de ventilateur reste en place même si le profil d'énergie change. Et si tu mets le ventilateur à 100 %, il tourne tout de suite au lieu de rester arrêté jusqu'à ce que la console chauffe.
* La limite de charge apparaît sur plus d'appareils. Si le tien n'indique pas à quel pourcentage il s'arrête, on te le dit aussi.
* Panel de Control respecte la limite de charge que tu as définie avec un autre programme. Et si tu l'actives puis fermes la section aussitôt, elle reste activée.
* Si tu attribues un bouton pour couper le son, il fonctionne maintenant en mode jeu. Avant, il ne faisait rien.
* Tu peux enregistrer le raccourci du HUD sur des consoles où aucun bouton n'était détecté.
* La VRAM affichée par le HUD est maintenant juste avec une puce graphique intégrée, car elle compte la mémoire partagée avec le système.
* Si les options de lancement répètent la commande du jeu, tu vois un bouton Réparer qui te montre ce qu'elles vont devenir. À cause de ça, certains jeux ne laissaient ni changer ni retirer Mako ou Lossless Scaling.
* L'éditeur d'options de lancement n'écrase plus ce que tu changes dans Steam pendant qu'il est ouvert. En plus, il enregistre même si tu le fermes aussitôt, et ne dit qu'il a enregistré que quand c'est vrai.
* Si tu écris autre chose qu'une bibliothèque dans le champ des bibliothèques, il te prévient et enregistre tout le reste.
* Le rendu OLED, les préréglages de couleur et le mode natif restent actifs quand tu les choisis. Avant, ils disparaissaient tout seuls au bout de 15 secondes.
* Si tu changes la limite de FPS depuis le menu de Steam, elle reste comme tu l'as laissée. Avant, elle revenait à l'ancienne valeur en quelques secondes.
* Les FPS, les Hz et le VRR que tu utilises sur l'écran de la console ne se mélangent plus avec ceux de la télé ou du moniteur.
* Le Mode téléchargement éteint aussi l'écran quand Steam ne remarque pas que tu as posé la console. Si tu bouges la souris, il comprend que tu es encore là.
* Avec l'égaliseur activé, le son ne reste plus sur la sortie casque si rien n'est branché. Quand tu branches un casque, il passe dessus, et quand tu le débranches, il revient où il était.
* Chaque sortie audio retrouve son propre volume quand tu désactives l'égaliseur, sans montée soudaine à 100 %.
* Les téléchargements de thèmes résistent mieux quand une partie de la connexion au serveur ne répond pas. Et si tu n'as pas internet, tu le sais en quelques secondes au lieu d'attendre plusieurs minutes.
* Si un thème ne peut pas être installé ou mis à jour, l'erreur reste affichée assez longtemps pour être lue.
* Associer votre compte fonctionne sur plus de réseaux et de téléphones. Si le téléphone pose problème, vous pouvez maintenant vous connecter depuis la console.
* Les thèmes disponibles seulement en Early apparaissent maintenant dans la liste. Et Crossbar a sa propre couverture et sa description.
* Les thèmes sont plus fluides quand tu ouvres une collection, la page d'un jeu ou les Paramètres de Steam sous Linux. Ça se remarque surtout avec les gros thèmes.


## [0.123.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.122.0...panel-de-control-v0.123.0) (2027-01-02)

### Español

* Mejoras en la gestión de los temas instalados.

### English

* Improvements to how installed themes are managed.

### Italiano

* Miglioramenti nella gestione dei temi installati.

### Deutsch

* Verbesserungen bei der Verwaltung installierter Themes.

### Português (Brasil)

* Melhorias no gerenciamento dos temas instalados.

### Français

* Améliorations de la gestion des thèmes installés.

## [0.122.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.121.0...panel-de-control-v0.122.0) (2027-01-01)

### Español

* Si un tema ofrece más de un canal de actualizaciones, puedes elegir cuál seguir desde su página, en SteamOS y en Windows. Puedes volver a la versión estable cuando quieras.
* Si un canal necesita tu cuenta, la vinculas desde el móvil con un código QR. Las versiones estables nunca la piden.
* Los temas que ya tienes instalados siguen funcionando sin conexión y aunque desvincules la cuenta.

### English

* If a theme offers more than one update channel, you can choose which one to follow from its page, on SteamOS and on Windows. You can go back to the stable version whenever you want.
* If a channel needs your account, you link it from your phone with a QR code. Stable versions never ask for it.
* Themes you already have installed keep working offline, even if you unlink your account.

### Italiano

* Se un tema offre più di un canale di aggiornamento, puoi scegliere quale seguire dalla sua pagina, su SteamOS e su Windows. Puoi tornare alla versione stabile quando vuoi.
* Se un canale richiede il tuo account, lo colleghi dal telefono con un codice QR. Le versioni stabili non lo chiedono mai.
* I temi già installati continuano a funzionare senza connessione, anche se scolleghi l'account.

### Deutsch

* Wenn ein Theme mehr als einen Updatekanal anbietet, kannst du auf seiner Seite wählen, welchem du folgst, unter SteamOS und Windows. Du kannst jederzeit zur stabilen Version zurückkehren.
* Wenn ein Kanal dein Konto braucht, verknüpfst du es am Handy mit einem QR-Code. Stabile Versionen fragen nie danach.
* Bereits installierte Themes funktionieren offline weiter, auch wenn du die Verknüpfung aufhebst.

### Português (Brasil)

* Se um tema oferece mais de um canal de atualizações, você pode escolher qual seguir na página dele, no SteamOS e no Windows. Dá para voltar à versão estável quando quiser.
* Se um canal precisa da sua conta, você a vincula pelo celular com um código QR. As versões estáveis nunca pedem isso.
* Os temas que você já tem instalados continuam funcionando sem conexão, mesmo que você desvincule a conta.

### Français

* Si un thème propose plusieurs canaux de mise à jour, tu peux choisir lequel suivre depuis sa page, sur SteamOS et sur Windows. Tu peux revenir à la version stable quand tu veux.
* Si un canal a besoin de ton compte, tu l'associes depuis ton téléphone avec un code QR. Les versions stables ne le demandent jamais.
* Les thèmes déjà installés continuent de fonctionner hors ligne, même si tu dissocies ton compte.

## [0.121.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.120.0...panel-de-control-v0.121.0) (2026-12-30)

### Español

* El HUD de Panel de Control llega a Windows. Ves sobre el juego los FPS, el frametime, el 1% low, la carga, las temperaturas, el consumo y la memoria.
* En Windows puedes elegir entre 11 plantillas y 34 estilos para el HUD, o crear el tuyo en el editor, también con el mando y sin cerrar el juego.
* El editor del HUD en Windows usa de fondo tus capturas y las imágenes de tus juegos de Steam, para ver cómo queda antes de jugar.
* En Windows puedes mostrar u ocultar el HUD con una combinación de botones del mando o de teclas.
* En la ROG Xbox Ally X con Windows, M1 y M2 sirven para el atajo del HUD y cada uno cuenta como un botón distinto.
* Para ver el HUD en Windows, pon el juego en ventana sin bordes.
* En Linux, la generación de frames funciona con HDR y sin HDR con todos los generadores. En pantallas HDR puedes activar o quitar el HDR en cada juego.
* La generación de frames también funciona en los juegos que abres desde Heroic y Lutris.
* Lossless Scaling ya no choca con otros plugins que también lo usan. Cada uno conserva sus archivos.
* Si otra herramienta borra o cambia lo que necesita el generador de frames para arrancar, Panel de Control lo recupera al abrir la página del juego.
* Cambiar de generador de frames o apagarlo ya no se queda a medias si faltan archivos o quedan restos de otra herramienta.
* Los juegos añadidos desde Heroic, Lutris o a mano vuelven a abrirse después de apagar el generador de frames. Los que ya no arrancaban por esto se arreglan solos.
* Mako 5 ya arranca con gráficas Intel en juegos como The Witcher 3, Red Dead Redemption 2 o Hogwarts Legacy.
* Lossless Scaling 4 avisa en las gráficas Intel de que es demasiado pesado para ellas.
* Panel de Control ya no confunde un juego con otro de nombre parecido. Pasaba con Control, que se tomaba por Space Control.
* Ya puedes pasar Lossless Scaling a Panel de Control aunque Steam todavía no haya descargado sus archivos.
* Cambiar de escalador ya no se detiene si otra herramienta sustituyó los archivos. El OptiScaler que hubiera se guarda con sus ajustes y puedes volver a ponerlo.
* Panel de Control ya no pide montar un disco por bibliotecas de Steam antiguas y vacías.
* Panel de Control reconoce más casos en los que OptiScaler falla y pasa a usar FSR 2, y así puede corregirlos.

### English

* The Panel de Control HUD comes to Windows. You can see FPS, frametime, 1% low, load, temperatures, power draw and memory over the game.
* On Windows you can choose from 11 templates and 34 styles for the HUD, or make your own in the editor, also with the controller and without closing the game.
* The HUD editor on Windows uses your screenshots and the art of your Steam games as background, so you can see how it looks before you play.
* On Windows you can show or hide the HUD with a combination of controller buttons or keys.
* On the ROG Xbox Ally X with Windows, M1 and M2 work for the HUD shortcut and each one counts as a different button.
* To see the HUD on Windows, set the game to borderless window.
* On Linux, frame generation works with and without HDR on every generator. On HDR screens you can turn HDR on or off for each game.
* Frame generation also works in games you open from Heroic and Lutris.
* Lossless Scaling no longer clashes with other plugins that use it too. Each one keeps its own files.
* If another tool deletes or changes what the frame generator needs to start, Panel de Control puts it back when you open the game's page.
* Switching frame generators or turning one off no longer stops halfway when files are missing or another tool left something behind.
* Games added from Heroic, Lutris or by hand open again after you turn the frame generator off. Games that had stopped starting because of this are fixed on their own.
* Mako 5 now starts on Intel graphics in games like The Witcher 3, Red Dead Redemption 2 or Hogwarts Legacy.
* Lossless Scaling 4 warns you on Intel graphics that it is too heavy for them.
* Panel de Control no longer mistakes a game for another one with a similar name. It happened with Control, which was taken for Space Control.
* You can now hand Lossless Scaling over to Panel de Control even if Steam has not downloaded its files yet.
* Switching upscalers no longer stops if another tool replaced the files. Any OptiScaler that was there is saved with its settings and you can put it back.
* Panel de Control no longer asks you to mount a drive because of old, empty Steam libraries.
* Panel de Control recognizes more cases where OptiScaler fails and falls back to FSR 2, so it can correct them.

### Italiano

* L'HUD di Panel de Control arriva su Windows. Sopra il gioco vedi FPS, frametime, 1% low, carico, temperature, consumo e memoria.
* Su Windows puoi scegliere tra 11 modelli e 34 stili per l'HUD, o crearne uno tuo nell'editor, anche con il controller e senza chiudere il gioco.
* L'editor dell'HUD su Windows usa come sfondo i tuoi screenshot e le immagini dei tuoi giochi di Steam, così vedi come viene prima di giocare.
* Su Windows puoi mostrare o nascondere l'HUD con una combinazione di pulsanti del controller o di tasti.
* Sulla ROG Xbox Ally X con Windows, M1 e M2 funzionano per la scorciatoia dell'HUD e ognuno conta come un pulsante diverso.
* Per vedere l'HUD su Windows, imposta il gioco in finestra senza bordi.
* Su Linux, la generazione dei fotogrammi funziona con e senza HDR con tutti i generatori. Sugli schermi HDR puoi attivare o disattivare l'HDR per ogni gioco.
* La generazione dei fotogrammi funziona anche nei giochi che apri da Heroic e Lutris.
* Lossless Scaling non va più in conflitto con altri plugin che lo usano. Ognuno conserva i suoi file.
* Se un altro strumento cancella o cambia quello che serve al generatore di fotogrammi per partire, Panel de Control lo ripristina quando apri la pagina del gioco.
* Cambiare generatore di fotogrammi o disattivarlo non resta più a metà se mancano dei file o se un altro strumento ha lasciato dei residui.
* I giochi aggiunti da Heroic, da Lutris o a mano si aprono di nuovo dopo aver disattivato il generatore di fotogrammi. Quelli che non partivano più per questo motivo si sistemano da soli.
* Mako 5 ora parte con le schede grafiche Intel in giochi come The Witcher 3, Red Dead Redemption 2 o Hogwarts Legacy.
* Lossless Scaling 4 avvisa sulle schede grafiche Intel che è troppo pesante per loro.
* Panel de Control non confonde più un gioco con un altro dal nome simile. Succedeva con Control, scambiato per Space Control.
* Ora puoi affidare Lossless Scaling a Panel de Control anche se Steam non ha ancora scaricato i suoi file.
* Cambiare upscaler non si interrompe più se un altro strumento ha sostituito i file. L'OptiScaler che c'era viene salvato con le sue impostazioni e puoi rimetterlo.
* Panel de Control non chiede più di montare un disco per vecchie librerie di Steam vuote.
* Panel de Control riconosce più casi in cui OptiScaler fallisce e passa a FSR 2, così può correggerli.

### Deutsch

* Das HUD von Panel de Control kommt auf Windows. Über dem Spiel siehst du FPS, Frametime, 1% Low, Auslastung, Temperaturen, Verbrauch und Speicher.
* Unter Windows kannst du für das HUD aus 11 Vorlagen und 34 Stilen wählen oder im Editor ein eigenes erstellen, auch mit dem Controller und ohne das Spiel zu schließen.
* Der HUD-Editor unter Windows nutzt deine Screenshots und die Bilder deiner Steam-Spiele als Hintergrund. So siehst du vor dem Spielen, wie es aussieht.
* Unter Windows kannst du das HUD mit einer Kombination aus Controllertasten oder Tastaturtasten ein- und ausblenden.
* Auf dem ROG Xbox Ally X mit Windows funktionieren M1 und M2 für das HUD-Tastenkürzel und zählen als zwei verschiedene Tasten.
* Damit du das HUD unter Windows siehst, stelle das Spiel auf randloses Fenster.
* Unter Linux funktioniert die Frame-Generierung mit allen Generatoren, mit HDR und ohne. Auf HDR-Bildschirmen kannst du HDR für jedes Spiel ein- oder ausschalten.
* Die Frame-Generierung funktioniert auch in Spielen, die du über Heroic und Lutris öffnest.
* Lossless Scaling kommt anderen Plugins, die es ebenfalls nutzen, nicht mehr in die Quere. Jedes behält seine eigenen Dateien.
* Löscht oder ändert ein anderes Tool etwas, das der Frame-Generator zum Starten braucht, stellt Panel de Control es beim Öffnen der Spielseite wieder her.
* Das Wechseln oder Ausschalten eines Frame-Generators bleibt nicht mehr auf halbem Weg stehen, wenn Dateien fehlen oder ein anderes Tool Reste hinterlassen hat.
* Spiele, die du über Heroic, Lutris oder von Hand hinzugefügt hast, öffnen sich nach dem Ausschalten des Frame-Generators wieder. Spiele, die deshalb nicht mehr starteten, werden automatisch repariert.
* Mako 5 startet jetzt mit Intel-Grafik in Spielen wie The Witcher 3, Red Dead Redemption 2 oder Hogwarts Legacy.
* Lossless Scaling 4 warnt bei Intel-Grafik, dass es dafür zu anspruchsvoll ist.
* Panel de Control verwechselt Spiele mit ähnlichen Namen nicht mehr. Das passierte bei Control, das für Space Control gehalten wurde.
* Du kannst Lossless Scaling jetzt auch dann an Panel de Control übergeben, wenn Steam die Dateien noch nicht heruntergeladen hat.
* Der Wechsel des Upscalers bricht nicht mehr ab, wenn ein anderes Tool die Dateien ersetzt hat. Ein vorhandenes OptiScaler wird mit seinen Einstellungen gesichert und du kannst es wiederherstellen.
* Panel de Control fordert dich wegen alter, leerer Steam-Bibliotheken nicht mehr auf, ein Laufwerk einzuhängen.
* Panel de Control erkennt mehr Fälle, in denen OptiScaler scheitert und auf FSR 2 zurückfällt, und kann sie so korrigieren.

### Português (Brasil)

* O HUD do Panel de Control chega ao Windows. Você vê sobre o jogo os FPS, o frametime, o 1% low, a carga, as temperaturas, o consumo e a memória.
* No Windows você pode escolher entre 11 modelos e 34 estilos para o HUD, ou criar o seu no editor, também com o controle e sem fechar o jogo.
* O editor do HUD no Windows usa como fundo suas capturas de tela e as imagens dos seus jogos da Steam, para você ver como fica antes de jogar.
* No Windows você pode mostrar ou ocultar o HUD com uma combinação de botões do controle ou de teclas.
* No ROG Xbox Ally X com Windows, M1 e M2 servem para o atalho do HUD e cada um conta como um botão diferente.
* Para ver o HUD no Windows, coloque o jogo em janela sem bordas.
* No Linux, a geração de quadros funciona com e sem HDR em todos os geradores. Em telas HDR você pode ativar ou desativar o HDR em cada jogo.
* A geração de quadros também funciona nos jogos que você abre pelo Heroic e pelo Lutris.
* O Lossless Scaling não entra mais em conflito com outros plugins que também o usam. Cada um mantém seus arquivos.
* Se outra ferramenta apagar ou mudar o que o gerador de quadros precisa para iniciar, o Panel de Control recupera ao abrir a página do jogo.
* Trocar de gerador de quadros ou desligá-lo não fica mais pela metade se faltarem arquivos ou se sobrarem restos de outra ferramenta.
* Os jogos adicionados pelo Heroic, pelo Lutris ou manualmente voltam a abrir depois de desligar o gerador de quadros. Os que não iniciavam mais por isso são corrigidos sozinhos.
* O Mako 5 agora inicia com gráficos Intel em jogos como The Witcher 3, Red Dead Redemption 2 ou Hogwarts Legacy.
* O Lossless Scaling 4 avisa nos gráficos Intel que é pesado demais para eles.
* O Panel de Control não confunde mais um jogo com outro de nome parecido. Acontecia com Control, que era tomado por Space Control.
* Agora você pode passar o Lossless Scaling para o Panel de Control mesmo que a Steam ainda não tenha baixado os arquivos dele.
* Trocar de upscaler não para mais se outra ferramenta substituiu os arquivos. O OptiScaler que estava lá é guardado com seus ajustes e você pode colocá-lo de volta.
* O Panel de Control não pede mais para montar um disco por causa de bibliotecas da Steam antigas e vazias.
* O Panel de Control reconhece mais casos em que o OptiScaler falha e passa a usar FSR 2, e assim pode corrigi-los.

### Français

* Le HUD de Panel de Control arrive sur Windows. Vous voyez par-dessus le jeu les FPS, le frametime, le 1% low, la charge, les températures, la consommation et la mémoire.
* Sur Windows, vous pouvez choisir parmi 11 modèles et 34 styles pour le HUD, ou créer le vôtre dans l'éditeur, aussi à la manette et sans fermer le jeu.
* L'éditeur du HUD sur Windows utilise en arrière-plan vos captures et les images de vos jeux Steam, pour voir le résultat avant de jouer.
* Sur Windows, vous pouvez afficher ou masquer le HUD avec une combinaison de boutons de la manette ou de touches.
* Sur la ROG Xbox Ally X avec Windows, M1 et M2 fonctionnent pour le raccourci du HUD et chacun compte comme un bouton différent.
* Pour voir le HUD sur Windows, mettez le jeu en fenêtre sans bordures.
* Sur Linux, la génération d'images fonctionne avec et sans HDR avec tous les générateurs. Sur les écrans HDR, vous pouvez activer ou désactiver le HDR pour chaque jeu.
* La génération d'images fonctionne aussi dans les jeux que vous ouvrez depuis Heroic et Lutris.
* Lossless Scaling n'entre plus en conflit avec les autres plugins qui l'utilisent aussi. Chacun garde ses fichiers.
* Si un autre outil supprime ou change ce dont le générateur d'images a besoin pour démarrer, Panel de Control le rétablit quand vous ouvrez la page du jeu.
* Changer de générateur d'images ou le désactiver ne s'arrête plus à mi-chemin s'il manque des fichiers ou s'il reste des traces d'un autre outil.
* Les jeux ajoutés depuis Heroic, Lutris ou à la main s'ouvrent de nouveau après la désactivation du générateur d'images. Ceux qui ne démarraient plus à cause de cela sont réparés automatiquement.
* Mako 5 démarre maintenant avec les puces graphiques Intel dans des jeux comme The Witcher 3, Red Dead Redemption 2 ou Hogwarts Legacy.
* Lossless Scaling 4 prévient sur les puces graphiques Intel qu'il est trop lourd pour elles.
* Panel de Control ne confond plus un jeu avec un autre au nom proche. Cela arrivait avec Control, pris pour Space Control.
* Vous pouvez maintenant confier Lossless Scaling à Panel de Control même si Steam n'a pas encore téléchargé ses fichiers.
* Changer d'upscaler ne s'arrête plus si un autre outil a remplacé les fichiers. L'OptiScaler déjà présent est sauvegardé avec ses réglages et vous pouvez le remettre.
* Panel de Control ne demande plus de monter un disque à cause d'anciennes bibliothèques Steam vides.
* Panel de Control reconnaît plus de cas où OptiScaler échoue et passe à FSR 2, et peut ainsi les corriger.

## [0.120.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.119.1...panel-de-control-v0.120.0) (2026-12-29)

### Español

* La barra de TDP de Steam y la de Panel de Control ahora son la misma. Cambias los vatios en cualquiera de las dos y la otra se mueve. Antes, lo que elegías en Steam duraba unos segundos.
* Si un juego tiene sus propios vatios, mover la barra de Steam cambia los de ese juego. Al cerrarlo vuelven los generales.
* Recién instalado, Panel de Control no toca los vatios hasta que eliges un valor.
* Si apagas el control de TDP, la consola recupera la potencia que tenía antes, con batería y con cargador.
* Si tienes otro plugin que también gestiona el TDP, eliges quién se encarga. Antes podían pasarse toda la partida cambiándose los vatios el uno al otro.
* Al final de Potencia siempre hay un botón para dejar de controlar el TDP con Panel de Control.
* Con Handheld Daemon, si eliges Panel de Control, tus vatios se aplican al momento.
* Auto-TDP ya funciona con objetivos por debajo de 60 FPS.
* Auto-TDP ya no vuelve enseguida a unos vatios con los que el juego acababa de ir mal.
* Si apagas el boost de la CPU o fijas el reloj de la GPU, tu ajuste se mantiene aunque el sistema lo cambie, también después de suspender.
* Si la consola se dormía con el boost apagado, al volver a encenderlo la CPU se podía quedar lenta hasta reiniciar. Ya recupera toda su velocidad.
* Si fijabas la frecuencia de la CPU con el boost apagado, al volver a automático se quedaba limitada aunque encendieras el boost. Ya vuelve a su velocidad máxima.
* Con el control de TDP apagado y la CPU sin ajustar, Panel de Control ya no cambia nada de la CPU.
* Panel de Control gasta mucha menos CPU al arrancar y mientras juegas con el ecualizador encendido. Se nota sobre todo con pocos vatios.
* Si la interfaz de Steam empieza a comerse la memoria con un juego abierto, Panel de Control la reinicia antes de que se congele la consola. El juego sigue abierto.
* En Steam Deck, ya puedes cambiar los vatios de un juego aunque Steam siga usando el perfil de otro que cerraste.
* En Steam Deck, si pides más vatios de los que admite la consola, se queda en el máximo posible. Antes podía quedarse con los del último juego.
* En la Legion Go S, bajar a 5 W dentro de un juego ya baja el consumo de verdad. Antes se quedaba en unos 15 W.
* En la ROG Flow Z13 ya se puede bajar de 28 W.
* En la ROG Xbox Ally se corrige que la consola gastara más vatios de los elegidos.
* La GPD Win Max 3 y la GPD Win 4 ya tienen su propio perfil, con sus vatios y su ventilador. Es experimental.
* En la GPD Win Max 3 ya puedes pasar de 40 W con el cargador.
* En la GPD Win 5, Panel de Control ya no enciende núcleos de la CPU que el sistema había dejado apagados. Eso podía congelarla.
* En la MSI Claw 8 AI+, apagar el control de TDP devuelve los vatios de fábrica.
* Se reconocen más modelos de Legion Go S, la MSI Claw 7 AI+ y la MSI Claw A1M. En las dos MSI el perfil es experimental.
* Si otro programa cambió los archivos de Lossless Scaling, Panel de Control ya puede volver a gestionarlos y guarda una copia de lo que había.
* En Linux, la página de cada juego muestra los mods que no instaló Panel de Control. Luma, ReShade y OptiScaler se pueden quitar y volver a poner.
* El tema que estás usando sale el primero de la lista.
* En algunas consolas ARM, activar un tema ya no descoloca la interfaz ni hace desaparecer Decky.
* En Ambiente, con la biblioteca de fondo y la opción Mezclar, Inicio muestra el arte del juego que tienes seleccionado. Antes se podía quedar fijo el de otro.
* En la Steam Machine, el HUD muestra la temperatura real de la CPU. Antes podía ser la de la gráfica.
* En la Legion Go ya se pueden grabar atajos para el HUD con los botones del mando.
* Los controles de potencia y CPU que el sistema no deja cambiar ya no aparecen.
* En consolas ARM se muestra la velocidad máxima de la CPU en lugar de un guion.
* Una versión nueva ya no se publica hasta que su archivo de instalación está listo.
* Los reportes incluyen más datos para encontrar antes los fallos.

### English

* Steam's TDP slider and the one in Panel de Control are now the same. Change the watts in either one and the other moves too. Before, what you picked in Steam only lasted a few seconds.
* If a game has its own watts, moving Steam's slider changes that game's value. When you close it, your general limit comes back.
* On a fresh install, Panel de Control does not touch the watts until you pick a value.
* If you turn off TDP control, the console goes back to the power it had before, on battery and plugged in.
* If you have another plugin that also manages TDP, you choose which one is in charge. Before, they could spend the whole game changing each other's watts.
* At the bottom of Power there is always a button to stop controlling TDP with Panel de Control.
* With Handheld Daemon, if you choose Panel de Control, your watts are applied right away.
* Auto-TDP now works with targets below 60 FPS.
* Auto-TDP no longer goes straight back to watts at which the game was just running badly.
* If you turn off CPU boost or set a fixed GPU clock, your setting stays even if the system changes it, also after sleep.
* If the console went to sleep with boost off, the CPU could stay slow after turning boost back on, until you restarted. It now gets its full speed back.
* If you set the CPU frequency with boost off, going back to automatic left it limited even after turning boost on. It now returns to its maximum speed.
* With TDP control off and the CPU left alone, Panel de Control no longer changes anything on the CPU.
* Panel de Control uses much less CPU at startup and while you play with the equalizer on. You will notice it most at low watts.
* If Steam's interface starts eating up memory with a game open, Panel de Control restarts it before the console freezes. The game stays open.
* On Steam Deck, you can now change a game's watts even if Steam is still using the profile of another game you closed.
* On Steam Deck, if you ask for more watts than the console accepts, it stays at the highest it can. Before, it could stay at the last game's watts.
* On the Legion Go S, going down to 5 W inside a game now really lowers power use. Before, it stayed at around 15 W.
* On the ROG Flow Z13 you can now go below 28 W.
* On the ROG Xbox Ally, the console no longer uses more watts than you chose.
* The GPD Win Max 3 and the GPD Win 4 now have their own profile, with their watts and their fan. It is experimental.
* On the GPD Win Max 3 you can now go above 40 W with the charger.
* On the GPD Win 5, Panel de Control no longer turns on CPU cores that the system had left off. That could freeze the console.
* On the MSI Claw 8 AI+, turning off TDP control brings back the factory watts.
* More Legion Go S models, the MSI Claw 7 AI+ and the MSI Claw A1M are now recognized. On both MSI models the profile is experimental.
* If another program changed the Lossless Scaling files, Panel de Control can now manage them again and keeps a copy of what was there.
* On Linux, each game's page shows the mods that Panel de Control did not install. Luma, ReShade and OptiScaler can be removed and put back.
* The theme you are using comes first in the list.
* On some ARM consoles, turning on a theme no longer breaks the layout or makes Decky disappear.
* In Ambient, with the library as background and the Blend option on, Home shows the art of the game you have selected. Before, it could stay on another game's art.
* On the Steam Machine, the HUD shows the real CPU temperature. Before, it could be the graphics card's.
* On the Legion Go you can now record HUD shortcuts with the controller buttons.
* Power and CPU controls that the system does not let you change no longer appear.
* On ARM consoles, the maximum CPU speed is shown instead of a dash.
* A new version is no longer published until its install file is ready.
* Reports include more data to find problems sooner.

### Italiano

* La barra del TDP di Steam e quella di Panel de Control ora sono la stessa. Cambi i watt in una delle due e si muove anche l'altra. Prima, quello che sceglievi in Steam durava pochi secondi.
* Se un gioco ha i suoi watt, spostare la barra di Steam cambia quelli di quel gioco. Quando lo chiudi tornano quelli generali.
* Appena installato, Panel de Control non tocca i watt finché non scegli un valore.
* Se disattivi il controllo del TDP, la console torna alla potenza che aveva prima, a batteria e con il caricatore.
* Se hai un altro plugin che gestisce il TDP, scegli tu chi se ne occupa. Prima potevano passare tutta la partita a cambiarsi i watt a vicenda.
* In fondo a Potenza c'è sempre un pulsante per smettere di controllare il TDP con Panel de Control.
* Con Handheld Daemon, se scegli Panel de Control, i tuoi watt si applicano subito.
* Auto-TDP ora funziona con obiettivi sotto i 60 FPS.
* Auto-TDP non torna più subito a dei watt con cui il gioco stava andando male.
* Se disattivi il boost della CPU o fissi il clock della GPU, la tua impostazione resta anche se il sistema la cambia, anche dopo la sospensione.
* Se la console andava in sospensione con il boost disattivato, riattivandolo la CPU poteva restare lenta fino al riavvio. Ora recupera tutta la sua velocità.
* Se fissavi la frequenza della CPU con il boost disattivato, tornando in automatico restava limitata anche riattivando il boost. Ora torna alla velocità massima.
* Con il controllo del TDP disattivato e la CPU non regolata, Panel de Control non cambia più nulla della CPU.
* Panel de Control usa molta meno CPU all'avvio e mentre giochi con l'equalizzatore attivo. Si nota soprattutto con pochi watt.
* Se l'interfaccia di Steam inizia a consumare tutta la memoria con un gioco aperto, Panel de Control la riavvia prima che la console si blocchi. Il gioco resta aperto.
* Su Steam Deck ora puoi cambiare i watt di un gioco anche se Steam usa ancora il profilo di un altro che hai chiuso.
* Su Steam Deck, se chiedi più watt di quelli che la console accetta, resta al massimo possibile. Prima poteva restare con quelli dell'ultimo gioco.
* Sulla Legion Go S, scendere a 5 W dentro un gioco ora riduce davvero i consumi. Prima restava intorno ai 15 W.
* Sulla ROG Flow Z13 ora si può scendere sotto i 28 W.
* Sulla ROG Xbox Ally la console non consuma più watt di quelli scelti.
* La GPD Win Max 3 e la GPD Win 4 ora hanno il loro profilo, con i loro watt e la loro ventola. È sperimentale.
* Sulla GPD Win Max 3 ora puoi superare i 40 W con il caricatore.
* Sulla GPD Win 5, Panel de Control non accende più i core della CPU che il sistema aveva lasciato spenti. Poteva bloccare la console.
* Sulla MSI Claw 8 AI+, disattivare il controllo del TDP riporta i watt di fabbrica.
* Vengono riconosciuti altri modelli di Legion Go S, la MSI Claw 7 AI+ e la MSI Claw A1M. Sulle due MSI il profilo è sperimentale.
* Se un altro programma ha cambiato i file di Lossless Scaling, Panel de Control può gestirli di nuovo e conserva una copia di quello che c'era.
* Su Linux, la pagina di ogni gioco mostra le mod che Panel de Control non ha installato. Luma, ReShade e OptiScaler si possono togliere e rimettere.
* Il tema che stai usando è il primo della lista.
* Su alcune console ARM, attivare un tema non scompone più l'interfaccia e non fa sparire Decky.
* In Atmosfera, con la libreria come sfondo e l'opzione Fondi, Home mostra l'immagine del gioco selezionato. Prima poteva restare quella di un altro.
* Sulla Steam Machine, l'HUD mostra la temperatura reale della CPU. Prima poteva essere quella della scheda grafica.
* Sulla Legion Go ora si possono registrare le scorciatoie dell'HUD con i pulsanti del controller.
* I controlli di potenza e CPU che il sistema non lascia cambiare non compaiono più.
* Sulle console ARM si vede la velocità massima della CPU al posto di un trattino.
* Una nuova versione non viene più pubblicata finché il suo file di installazione non è pronto.
* Le segnalazioni includono più dati per trovare prima i problemi.

### Deutsch

* Der TDP-Regler von Steam und der von Panel de Control sind jetzt derselbe. Änderst du die Watt an einem, bewegt sich der andere mit. Vorher hielt deine Auswahl in Steam nur ein paar Sekunden.
* Hat ein Spiel eigene Watt, ändert der Regler von Steam die Watt dieses Spiels. Nach dem Schließen gilt wieder dein allgemeines Limit.
* Frisch installiert ändert Panel de Control die Watt erst, wenn du einen Wert auswählst.
* Schaltest du die TDP-Steuerung aus, bekommt die Konsole die Leistung von vorher zurück, im Akkubetrieb und am Netzteil.
* Wenn ein anderes Plugin ebenfalls das TDP steuert, entscheidest du, welches zuständig ist. Vorher konnten sie sich das ganze Spiel über gegenseitig die Watt ändern.
* Unten in Leistung gibt es immer eine Schaltfläche, um das TDP nicht mehr mit Panel de Control zu steuern.
* Wählst du bei Handheld Daemon Panel de Control aus, gelten deine Watt sofort.
* Auto-TDP funktioniert jetzt auch mit Zielen unter 60 FPS.
* Auto-TDP kehrt nicht mehr sofort zu Watt zurück, mit denen das Spiel gerade schlecht lief.
* Schaltest du den CPU-Boost aus oder legst den GPU-Takt fest, bleibt deine Einstellung erhalten, auch wenn das System sie ändert und auch nach dem Standby.
* Ging die Konsole mit ausgeschaltetem Boost in den Standby, konnte die CPU nach dem Einschalten des Boosts bis zum Neustart langsam bleiben. Jetzt erreicht sie wieder ihre volle Geschwindigkeit.
* Hattest du die CPU-Frequenz bei ausgeschaltetem Boost festgelegt, blieb sie nach der Rückkehr zu Automatisch begrenzt, auch mit Boost. Jetzt erreicht sie wieder ihr Maximum.
* Bei ausgeschalteter TDP-Steuerung und unveränderter CPU ändert Panel de Control nichts mehr an der CPU.
* Panel de Control braucht beim Start und beim Spielen mit Equalizer viel weniger CPU. Das merkst du vor allem bei wenig Watt.
* Wenn die Oberfläche von Steam bei offenem Spiel immer mehr Speicher belegt, startet Panel de Control sie neu, bevor die Konsole einfriert. Das Spiel bleibt offen.
* Auf dem Steam Deck kannst du jetzt die Watt eines Spiels ändern, auch wenn Steam noch das Profil eines geschlossenen Spiels verwendet.
* Verlangst du auf dem Steam Deck mehr Watt, als die Konsole zulässt, bleibt sie beim höchstmöglichen Wert. Vorher konnte sie bei den Watt des letzten Spiels bleiben.
* Auf dem Legion Go S senken 5 W im Spiel jetzt wirklich den Verbrauch. Vorher blieb er bei etwa 15 W.
* Auf dem ROG Flow Z13 kannst du jetzt unter 28 W gehen.
* Auf dem ROG Xbox Ally verbraucht die Konsole nicht mehr Watt als gewählt.
* Der GPD Win Max 3 und der GPD Win 4 haben jetzt ein eigenes Profil mit ihren Watt und ihrem Lüfter. Es ist experimentell.
* Auf dem GPD Win Max 3 kannst du am Netzteil jetzt über 40 W gehen.
* Auf dem GPD Win 5 schaltet Panel de Control keine CPU-Kerne mehr ein, die das System ausgeschaltet hatte. Das konnte die Konsole einfrieren.
* Auf dem MSI Claw 8 AI+ bringt das Ausschalten der TDP-Steuerung die Werkswerte zurück.
* Weitere Modelle des Legion Go S, der MSI Claw 7 AI+ und der MSI Claw A1M werden erkannt. Bei beiden MSI ist das Profil experimentell.
* Hat ein anderes Programm die Dateien von Lossless Scaling geändert, kann Panel de Control sie jetzt wieder verwalten und behält eine Kopie der vorherigen Dateien.
* Unter Linux zeigt die Seite jedes Spiels die Mods, die nicht von Panel de Control stammen. Luma, ReShade und OptiScaler lassen sich entfernen und wieder einsetzen.
* Das Theme, das du gerade verwendest, steht in der Liste ganz oben.
* Auf einigen ARM-Konsolen verschiebt ein aktiviertes Theme nicht mehr die Oberfläche und lässt Decky nicht mehr verschwinden.
* In Ambiente zeigt die Startseite mit der Bibliothek als Hintergrund und der Option Mischen das Bild des ausgewählten Spiels. Vorher konnte das eines anderen stehen bleiben.
* Auf der Steam Machine zeigt das HUD die echte Temperatur der CPU. Vorher konnte es die der Grafikkarte sein.
* Auf dem Legion Go lassen sich HUD-Kürzel jetzt mit den Controller-Tasten aufnehmen.
* Regler für Leistung und CPU, die das System nicht ändern lässt, werden nicht mehr angezeigt.
* Auf ARM-Konsolen steht jetzt die maximale CPU-Geschwindigkeit statt eines Strichs.
* Eine neue Version wird erst veröffentlicht, wenn ihre Installationsdatei fertig ist.
* Berichte enthalten mehr Daten, um Fehler schneller zu finden.

### Português (Brasil)

* A barra de TDP do Steam e a do Panel de Control agora são a mesma. Você muda os watts em qualquer uma delas e a outra se move. Antes, o que você escolhia no Steam durava poucos segundos.
* Se um jogo tem seus próprios watts, mover a barra do Steam muda os desse jogo. Ao fechar, voltam os gerais.
* Recém-instalado, o Panel de Control não mexe nos watts até você escolher um valor.
* Se você desligar o controle de TDP, o console volta à potência que tinha antes, na bateria e no carregador.
* Se você tem outro plugin que também gerencia o TDP, escolhe qual deles cuida disso. Antes, eles podiam passar a partida inteira mudando os watts um do outro.
* No fim de Potência há sempre um botão para deixar de controlar o TDP com o Panel de Control.
* Com o Handheld Daemon, se você escolher o Panel de Control, seus watts são aplicados na hora.
* O Auto-TDP agora funciona com metas abaixo de 60 FPS.
* O Auto-TDP não volta mais logo em seguida para watts com os quais o jogo estava indo mal.
* Se você desligar o boost da CPU ou fixar o clock da GPU, seu ajuste é mantido mesmo que o sistema o mude, também depois de suspender.
* Se o console era suspenso com o boost desligado, ao ligá-lo de novo a CPU podia ficar lenta até reiniciar. Agora ela recupera toda a velocidade.
* Se você fixava a frequência da CPU com o boost desligado, ao voltar para o automático ela ficava limitada mesmo ligando o boost. Agora ela volta à velocidade máxima.
* Com o controle de TDP desligado e a CPU sem ajustes, o Panel de Control não muda mais nada na CPU.
* O Panel de Control usa muito menos CPU ao iniciar e enquanto você joga com o equalizador ligado. Dá para notar principalmente com poucos watts.
* Se a interface do Steam começar a consumir a memória com um jogo aberto, o Panel de Control a reinicia antes que o console trave. O jogo continua aberto.
* No Steam Deck, agora dá para mudar os watts de um jogo mesmo que o Steam ainda use o perfil de outro que você fechou.
* No Steam Deck, se você pedir mais watts do que o console aceita, ele fica no máximo possível. Antes, podia ficar com os do último jogo.
* No Legion Go S, baixar para 5 W dentro de um jogo agora reduz mesmo o consumo. Antes, ficava em uns 15 W.
* No ROG Flow Z13 agora dá para baixar de 28 W.
* No ROG Xbox Ally, o console não gasta mais watts do que os escolhidos.
* O GPD Win Max 3 e o GPD Win 4 agora têm seu próprio perfil, com seus watts e sua ventoinha. É experimental.
* No GPD Win Max 3 agora dá para passar de 40 W com o carregador.
* No GPD Win 5, o Panel de Control não liga mais núcleos da CPU que o sistema tinha deixado desligados. Isso podia travar o console.
* No MSI Claw 8 AI+, desligar o controle de TDP traz de volta os watts de fábrica.
* Mais modelos do Legion Go S, o MSI Claw 7 AI+ e o MSI Claw A1M são reconhecidos. Nos dois MSI o perfil é experimental.
* Se outro programa mudou os arquivos do Lossless Scaling, o Panel de Control agora pode voltar a gerenciá-los e guarda uma cópia do que havia.
* No Linux, a página de cada jogo mostra os mods que o Panel de Control não instalou. Luma, ReShade e OptiScaler podem ser removidos e colocados de volta.
* O tema que você está usando aparece primeiro na lista.
* Em alguns consoles ARM, ativar um tema não desarruma mais a interface nem faz o Decky sumir.
* Em Ambiente, com a biblioteca de fundo e a opção Misturar, o Início mostra a arte do jogo selecionado. Antes, podia ficar parada a de outro.
* Na Steam Machine, o HUD mostra a temperatura real da CPU. Antes, podia ser a da placa de vídeo.
* No Legion Go agora dá para gravar atalhos do HUD com os botões do controle.
* Os controles de potência e CPU que o sistema não deixa mudar não aparecem mais.
* Em consoles ARM aparece a velocidade máxima da CPU em vez de um traço.
* Uma nova versão só é publicada quando o arquivo de instalação está pronto.
* Os relatórios incluem mais dados para encontrar os problemas mais cedo.

### Français

* Le curseur TDP de Steam et celui de Panel de Control ne font plus qu'un. Changez les watts dans l'un et l'autre bouge aussi. Avant, votre choix dans Steam ne durait que quelques secondes.
* Si un jeu a ses propres watts, le curseur de Steam change ceux de ce jeu. À sa fermeture, votre limite générale revient.
* Juste après l'installation, Panel de Control ne touche pas aux watts tant que vous n'avez pas choisi de valeur.
* Si vous désactivez le contrôle du TDP, la console retrouve la puissance qu'elle avait avant, sur batterie comme sur secteur.
* Si un autre plugin gère aussi le TDP, vous choisissez lequel s'en charge. Avant, ils pouvaient passer toute la partie à changer les watts l'un de l'autre.
* En bas de Puissance, il y a toujours un bouton pour ne plus contrôler le TDP avec Panel de Control.
* Avec Handheld Daemon, si vous choisissez Panel de Control, vos watts sont appliqués tout de suite.
* Auto-TDP fonctionne maintenant avec des objectifs inférieurs à 60 FPS.
* Auto-TDP ne revient plus aussitôt à des watts avec lesquels le jeu tournait mal.
* Si vous désactivez le boost du CPU ou fixez la fréquence du GPU, votre réglage est conservé même si le système le change, y compris après une mise en veille.
* Si la console se mettait en veille avec le boost désactivé, le CPU pouvait rester lent après sa réactivation, jusqu'au redémarrage. Il retrouve maintenant toute sa vitesse.
* Si vous aviez fixé la fréquence du CPU avec le boost désactivé, il restait limité après le retour en automatique, même avec le boost. Il revient maintenant à sa vitesse maximale.
* Avec le contrôle du TDP désactivé et le CPU non réglé, Panel de Control ne change plus rien au CPU.
* Panel de Control utilise beaucoup moins de CPU au démarrage et quand vous jouez avec l'égaliseur activé. Cela se remarque surtout avec peu de watts.
* Si l'interface de Steam se met à dévorer la mémoire avec un jeu ouvert, Panel de Control la redémarre avant que la console ne se fige. Le jeu reste ouvert.
* Sur Steam Deck, vous pouvez maintenant changer les watts d'un jeu même si Steam utilise encore le profil d'un autre jeu fermé.
* Sur Steam Deck, si vous demandez plus de watts que la console n'en accepte, elle reste au maximum possible. Avant, elle pouvait garder ceux du dernier jeu.
* Sur la Legion Go S, descendre à 5 W dans un jeu réduit maintenant vraiment la consommation. Avant, elle restait à environ 15 W.
* Sur la ROG Flow Z13, vous pouvez maintenant descendre sous 28 W.
* Sur la ROG Xbox Ally, la console ne consomme plus davantage de watts que ceux choisis.
* La GPD Win Max 3 et la GPD Win 4 ont maintenant leur propre profil, avec leurs watts et leur ventilateur. Il est expérimental.
* Sur la GPD Win Max 3, vous pouvez maintenant dépasser 40 W avec le chargeur.
* Sur la GPD Win 5, Panel de Control n'allume plus les cœurs du CPU que le système avait laissés éteints. Cela pouvait figer la console.
* Sur la MSI Claw 8 AI+, désactiver le contrôle du TDP rétablit les watts d'usine.
* D'autres modèles de Legion Go S, la MSI Claw 7 AI+ et la MSI Claw A1M sont reconnus. Sur les deux MSI, le profil est expérimental.
* Si un autre programme a modifié les fichiers de Lossless Scaling, Panel de Control peut maintenant les gérer à nouveau et garde une copie de ce qu'il y avait.
* Sous Linux, la page de chaque jeu affiche les mods que Panel de Control n'a pas installés. Luma, ReShade et OptiScaler peuvent être retirés puis remis.
* Le thème que vous utilisez apparaît en premier dans la liste.
* Sur certaines consoles ARM, activer un thème ne dérègle plus l'interface et ne fait plus disparaître Decky.
* Dans Ambiance, avec la bibliothèque en fond et l'option Mélanger, l'accueil affiche l'image du jeu sélectionné. Avant, celle d'un autre pouvait rester.
* Sur la Steam Machine, le HUD affiche la vraie température du CPU. Avant, cela pouvait être celle de la carte graphique.
* Sur la Legion Go, vous pouvez maintenant enregistrer des raccourcis du HUD avec les boutons de la manette.
* Les réglages de puissance et de CPU que le système ne permet pas de changer n'apparaissent plus.
* Sur les consoles ARM, la vitesse maximale du CPU s'affiche à la place d'un tiret.
* Une nouvelle version n'est plus publiée tant que son fichier d'installation n'est pas prêt.
* Les rapports contiennent plus de données pour trouver les problèmes plus tôt.

## [0.119.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.119.0...panel-de-control-v0.119.1) (2026-12-26)

### Español

* En Steam Deck, al cerrar un juego con su propio límite de vatios, la consola vuelve a tu límite general. Antes podía quedarse con el del juego.
* En Steam Deck, Panel de Control ya puede cambiar los vatios después de encender la consola. Antes no funcionaba hasta que abrías el menú de rendimiento de Steam.
* En Steam Deck, un error al guardar los límites avanzados de vatios ya no impide volver a cambiarlos.
* Al arrastrar la barra de vatios se aplica siempre el último valor que eliges.
* Si cambias los vatios y enseguida cierras el menú o abres un juego, el cambio ya no se pierde.
* En la ROG Ally, volver a los ventiladores automáticos ya no sube el consumo por encima de tus vatios.
* En la ROG Ally con Handheld Daemon, los vatios que elegiste se aplican al encender la consola. Antes a veces se ignoraban.
* En los ajustes de vatios, el boost muestra el valor mínimo que acepta tu consola.
* La Legion Go 2 y algunas Legion Go S no dejan cambiar los vatios con un 20 % de batería o menos. Ahora se avisa y tu límite se aplica en cuanto es posible.
* Si una Legion Go rechaza un cambio de vatios, Panel de Control comprueba que se ha recuperado el límite anterior.
* En la primera Legion Go, se avisa si Secure Boot impide usar tu curva de ventilador.
* En la OneXPlayer 3, si desbloqueas el límite de vatios, el máximo pasa de 45 a 40 W. Es lo que indica el fabricante.
* Auto-TDP deja de subir los vatios cuando no consigue más FPS.
* Al apagar Auto-TDP dentro de un juego vuelven tus vatios manuales.
* Con Auto-TDP encendido y ningún juego abierto, si otro programa te baja los vatios, Panel de Control los recupera.
* Al cambiar los ajustes de Auto-TDP, el estado del cargador y el límite de vatios que ves en pantalla son los actuales.
* Panel de Control ya no se bloquea unos segundos en consolas que tardan en responder.
* Los juegos instalados en su versión de Linux ya pueden usar escaladores. Panel de Control los pasa a la de Windows y puedes volver cuando quieras.
* Lossless Scaling ya genera frames en los juegos donde usas Mako solo para escalar.
* Mako se puede volver a activar en juegos donde daba error al guardar las opciones de lanzamiento.
* Si quedan restos de Mako en las opciones de lanzamiento de un juego, el botón para quitarlos ahora los borra todos.
* Si usas Mako con un objetivo de FPS, ya no aparece un multiplicador de frames que no se está usando.
* Los juegos que no son de Steam vuelven a mostrar la etiqueta de Mako en la portada.
* FSR 4 ya funciona en Octopath Traveler.
* En Little Nightmares se avisa de que FSR necesita una resolución 16:9.
* En Linux, los mods de Sparking! ZERO, Rogue Trader y GTA IV siguen disponibles aunque el juego se actualice.
* Luma se puede volver a instalar en los juegos de Unreal Engine compatibles, Dishonored 2 y Watch Dogs 2.
* Panel de Control ya encuentra los juegos guardados en una segunda tarjeta de memoria o en una que acabas de cambiar.
* Si un juego está en una segunda tarjeta de memoria, ya puedes elegir su ejecutable a mano.
* Los juegos añadidos a Steam a mano que tienen símbolos como & en el nombre del archivo ya pueden usar Mako, Lossless Scaling y los escaladores.
* Al editar las opciones de lanzamiento de un juego, el editor ya no se queda colgado al guardar ni pierde cambios.
* Ya no se puede cambiar ni quitar un escalador con el juego abierto, para no dañarlo.
* Tener un juego abierto ya no bloquea los cambios en otro de nombre parecido, como Portal y Portal 2.
* Se puede cambiar o quitar un escalador aunque los datos del juego en Steam estén dañados.
* En Windows se puede quitar un escalador aunque el juego se haya actualizado.
* Si Panel de Control fija la calidad del escalador, ahora avisa de que cambiarla dentro del juego no tiene efecto.
* Al apagar el HUD de Panel de Control también desaparece el de Steam, que a veces se quedaba en pantalla.
* El HUD v2 avisa de que solo se ve dentro de un juego.
* El modo Descarga ya no se apaga solo si un stick no queda bien centrado al soltarlo.
* El panel JSAUX Pixel se apaga al suspender, apagar o reiniciar.
* En la Retroid Pocket Duo con Armada, la pantalla de abajo ya no sale girada.
* Buscar actualizaciones ya no falla cuando GitHub limita las consultas de tu conexión.
* Tras actualizar, ya no quedan varias copias de Panel de Control cambiando los vatios y los ventiladores a la vez.
* Si hay una copia antigua de Panel de Control en otra carpeta, se desactiva sola.
* Los reportes incluyen más datos para encontrar antes los fallos.

### English

* On Steam Deck, when you close a game with its own power limit, the console goes back to your general limit. Before, it could stay on the game’s limit.
* On Steam Deck, Panel de Control can now change the watts after you turn on the console. Before, it did not work until you opened Steam’s performance menu.
* On Steam Deck, an error while saving the advanced power limits no longer stops you from changing them again.
* Dragging the power slider always applies the last value you pick.
* If you change the watts and then quickly close the menu or open a game, the change is no longer lost.
* On the ROG Ally, going back to automatic fans no longer pushes power use above your limit.
* On the ROG Ally with Handheld Daemon, the watts you chose are applied when you turn on the console. Before, they were sometimes ignored.
* In the power settings, boost shows the lowest value your console accepts.
* The Legion Go 2 and some Legion Go S models do not allow power changes at 20% battery or less. You now get a notice, and your limit is applied as soon as possible.
* If a Legion Go rejects a power change, Panel de Control checks that the previous limit is back in place.
* On the first Legion Go, you get a notice if Secure Boot is blocking your fan curve.
* On the OneXPlayer 3, if you unlock the power limit, the maximum is now 40 W instead of 45. That is what the manufacturer states.
* Auto-TDP stops raising the watts when it gains no extra FPS.
* Turning Auto-TDP off inside a game brings back your manual watts.
* With Auto-TDP on and no game open, if another program lowers your watts, Panel de Control restores them.
* When you change the Auto-TDP settings, the charger status and power limit on screen are the current ones.
* Panel de Control no longer freezes for a few seconds on consoles that are slow to respond.
* Games installed in their Linux version can now use upscalers. Panel de Control switches them to the Windows version, and you can go back at any time.
* Lossless Scaling now generates frames in games where you use Mako only for upscaling.
* Mako can be turned on again in games where saving the launch options failed.
* If Mako left anything behind in a game’s launch options, the button to remove it now clears everything.
* If you use Mako with a target FPS, it no longer shows a frame multiplier that is not in use.
* Non-Steam games show the Mako label on their cover again.
* FSR 4 now works in Octopath Traveler.
* In Little Nightmares, a notice explains that FSR needs a 16:9 resolution.
* On Linux, the mods for Sparking! ZERO, Rogue Trader and GTA IV stay available after a game update.
* Luma can be installed again in supported Unreal Engine games, Dishonored 2 and Watch Dogs 2.
* Panel de Control now finds games stored on a second memory card or on one you have just swapped.
* If a game is on a second memory card, you can now pick its executable by hand.
* Games you added to Steam yourself with symbols such as & in the file name can now use Mako, Lossless Scaling and the upscalers.
* When you edit a game’s launch options, the editor no longer hangs while saving or loses changes.
* An upscaler can no longer be changed or removed while its game is running, to avoid damaging it.
* A running game no longer blocks changes to another one with a similar name, such as Portal and Portal 2.
* An upscaler can be changed or removed even if Steam’s data for the game is damaged.
* On Windows, an upscaler can be removed even if the game has been updated.
* If Panel de Control sets the upscaler quality, it now tells you that changing it inside the game has no effect.
* Turning off the Panel de Control HUD also hides Steam’s own, which sometimes stayed on screen.
* HUD v2 now tells you that it only shows inside a game.
* Download mode no longer turns itself off if a stick does not sit fully centered when released.
* The JSAUX Pixel panel turns off when you suspend, shut down or restart.
* On the Retroid Pocket Duo with Armada, the bottom screen is no longer rotated.
* Checking for updates no longer fails when GitHub limits requests from your connection.
* After an update, several copies of Panel de Control no longer change the watts and fans at the same time.
* An older copy of Panel de Control in another folder is turned off automatically.
* Reports include more data to help find problems sooner.

### Italiano

* Su Steam Deck, quando chiudi un gioco con un proprio limite di watt, la console torna al tuo limite generale. Prima poteva restare su quello del gioco.
* Su Steam Deck, Panel de Control ora può cambiare i watt dopo l’accensione della console. Prima non funzionava finché non aprivi il menu delle prestazioni di Steam.
* Su Steam Deck, un errore nel salvare i limiti avanzati dei watt non impedisce più di cambiarli di nuovo.
* Trascinando la barra dei watt si applica sempre l’ultimo valore scelto.
* Se cambi i watt e subito dopo chiudi il menu o apri un gioco, la modifica non si perde più.
* Su ROG Ally, tornare alle ventole automatiche non fa più salire i consumi oltre il tuo limite.
* Su ROG Ally con Handheld Daemon, i watt che hai scelto si applicano all’accensione della console. Prima a volte venivano ignorati.
* Nelle impostazioni dei watt, il boost mostra il valore minimo accettato dalla tua console.
* Legion Go 2 e alcune Legion Go S non permettono di cambiare i watt con la batteria al 20% o meno. Ora compare un avviso e il tuo limite si applica appena possibile.
* Se una Legion Go rifiuta una modifica dei watt, Panel de Control controlla che sia tornato il limite precedente.
* Sulla prima Legion Go compare un avviso se Secure Boot blocca la tua curva della ventola.
* Su OneXPlayer 3, se sblocchi il limite di watt, il massimo passa da 45 a 40 W. È quanto indica il produttore.
* Auto-TDP smette di aumentare i watt quando non ottiene più FPS.
* Spegnendo Auto-TDP durante un gioco tornano i tuoi watt manuali.
* Con Auto-TDP acceso e nessun gioco aperto, se un altro programma abbassa i watt, Panel de Control li ripristina.
* Quando cambi le impostazioni di Auto-TDP, lo stato del caricatore e il limite di watt sullo schermo sono quelli attuali.
* Panel de Control non si blocca più per qualche secondo sulle console lente a rispondere.
* I giochi installati nella versione Linux ora possono usare gli upscaler. Panel de Control li passa alla versione Windows e puoi tornare indietro quando vuoi.
* Lossless Scaling ora genera frame nei giochi in cui usi Mako solo per l’upscaling.
* Mako si può riattivare nei giochi in cui il salvataggio delle opzioni di avvio dava errore.
* Se restano tracce di Mako nelle opzioni di avvio di un gioco, il pulsante per rimuoverle ora le cancella tutte.
* Se usi Mako con un obiettivo di FPS, non compare più un moltiplicatore di frame che non è in uso.
* I giochi non Steam mostrano di nuovo l’etichetta di Mako sulla copertina.
* FSR 4 ora funziona in Octopath Traveler.
* In Little Nightmares un avviso spiega che FSR richiede una risoluzione 16:9.
* Su Linux, le mod di Sparking! ZERO, Rogue Trader e GTA IV restano disponibili anche se il gioco si aggiorna.
* Luma si può installare di nuovo nei giochi Unreal Engine compatibili, in Dishonored 2 e in Watch Dogs 2.
* Panel de Control ora trova i giochi salvati su una seconda scheda di memoria o su una appena cambiata.
* Se un gioco è su una seconda scheda di memoria, ora puoi scegliere a mano il suo eseguibile.
* I giochi aggiunti a mano a Steam con simboli come & nel nome del file ora possono usare Mako, Lossless Scaling e gli upscaler.
* Quando modifichi le opzioni di avvio di un gioco, l’editor non si blocca più durante il salvataggio e non perde modifiche.
* Non si può più cambiare o rimuovere un upscaler mentre il gioco è aperto, per non danneggiarlo.
* Un gioco aperto non blocca più le modifiche a un altro con un nome simile, come Portal e Portal 2.
* Si può cambiare o rimuovere un upscaler anche se i dati del gioco in Steam sono danneggiati.
* Su Windows puoi rimuovere un upscaler anche se il gioco è stato aggiornato.
* Se è Panel de Control a impostare la qualità dell’upscaler, ora avvisa che cambiarla nel gioco non ha effetto.
* Spegnendo l’HUD di Panel de Control sparisce anche quello di Steam, che a volte restava sullo schermo.
* L’HUD v2 avvisa che si vede solo durante il gioco.
* La Modalità download non si spegne più da sola se uno stick non torna bene al centro quando lo lasci.
* Il pannello JSAUX Pixel si spegne quando sospendi, spegni o riavvii.
* Su Retroid Pocket Duo con Armada, lo schermo inferiore non appare più ruotato.
* La ricerca di aggiornamenti non fallisce più quando GitHub limita le richieste della tua connessione.
* Dopo un aggiornamento non restano più varie copie di Panel de Control che cambiano watt e ventole insieme.
* Una vecchia copia di Panel de Control in un’altra cartella si disattiva da sola.
* Le segnalazioni includono più dati per trovare prima i problemi.

### Deutsch

* Wenn du auf dem Steam Deck ein Spiel mit eigenem Wattlimit schließt, gilt wieder dein allgemeines Limit. Vorher konnte das Limit des Spiels bestehen bleiben.
* Auf dem Steam Deck kann Panel de Control die Watt jetzt nach dem Einschalten der Konsole ändern. Vorher ging das erst, wenn du das Leistungsmenü von Steam geöffnet hattest.
* Auf dem Steam Deck verhindert ein Fehler beim Speichern der erweiterten Wattlimits nicht mehr, dass du sie erneut änderst.
* Beim Ziehen des Wattreglers gilt immer der zuletzt gewählte Wert.
* Wenn du die Watt änderst und gleich danach das Menü schließt oder ein Spiel startest, geht die Änderung nicht mehr verloren.
* Auf dem ROG Ally steigt der Verbrauch nicht mehr über dein Limit, wenn du zur automatischen Lüftersteuerung zurückkehrst.
* Auf dem ROG Ally mit Handheld Daemon werden deine gewählten Watt beim Einschalten der Konsole gesetzt. Vorher wurden sie manchmal ignoriert.
* In den Watt-Einstellungen zeigt der Boost den niedrigsten Wert, den deine Konsole annimmt.
* Das Legion Go 2 und einige Legion Go S erlauben bei 20 % Akku oder weniger keine Änderung der Watt. Jetzt erscheint ein Hinweis, und dein Limit wird gesetzt, sobald es möglich ist.
* Lehnt ein Legion Go eine Änderung der Watt ab, prüft Panel de Control, ob das vorherige Limit wieder gilt.
* Auf dem ersten Legion Go erscheint ein Hinweis, wenn Secure Boot deine Lüfterkurve blockiert.
* Wenn du auf dem OneXPlayer 3 das Wattlimit freischaltest, liegt das Maximum jetzt bei 40 statt 45 W. Das entspricht der Angabe des Herstellers.
* Auto-TDP erhöht die Watt nicht weiter, wenn das keine zusätzlichen FPS bringt.
* Schaltest du Auto-TDP im Spiel aus, gelten wieder deine manuell eingestellten Watt.
* Ist Auto-TDP an und kein Spiel offen, stellt Panel de Control deine Watt wieder her, wenn ein anderes Programm sie senkt.
* Wenn du die Auto-TDP-Einstellungen änderst, zeigt der Bildschirm den aktuellen Ladestatus und das aktuelle Wattlimit.
* Panel de Control hängt nicht mehr einige Sekunden lang auf Konsolen, die langsam antworten.
* Spiele, die in der Linux-Version installiert sind, können jetzt Upscaler nutzen. Panel de Control wechselt zur Windows-Version, und du kannst jederzeit zurück.
* Lossless Scaling erzeugt jetzt Frames in Spielen, in denen du Mako nur zum Hochskalieren nutzt.
* Mako lässt sich wieder in Spielen einschalten, in denen das Speichern der Startoptionen fehlschlug.
* Sind in den Startoptionen eines Spiels noch Reste von Mako vorhanden, löscht die Schaltfläche zum Entfernen jetzt alle.
* Wenn du Mako mit einem FPS-Ziel nutzt, erscheint kein Frame-Multiplikator mehr, der gar nicht verwendet wird.
* Nicht-Steam-Spiele zeigen wieder das Mako-Etikett auf dem Cover.
* FSR 4 funktioniert jetzt in Octopath Traveler.
* Bei Little Nightmares weist ein Hinweis darauf hin, dass FSR eine 16:9-Auflösung braucht.
* Unter Linux bleiben die Mods für Sparking! ZERO, Rogue Trader und GTA IV nach einem Spiel-Update verfügbar.
* Luma lässt sich wieder in unterstützten Unreal-Engine-Spielen, Dishonored 2 und Watch Dogs 2 installieren.
* Panel de Control findet jetzt Spiele auf einer zweiten oder gerade gewechselten Speicherkarte.
* Liegt ein Spiel auf einer zweiten Speicherkarte, kannst du seine Programmdatei jetzt von Hand auswählen.
* Selbst zu Steam hinzugefügte Spiele mit Zeichen wie & im Dateinamen können jetzt Mako, Lossless Scaling und die Upscaler nutzen.
* Wenn du die Startoptionen eines Spiels bearbeitest, bleibt der Editor beim Speichern nicht mehr hängen und verliert keine Änderungen.
* Ein Upscaler lässt sich nicht mehr ändern oder entfernen, während das Spiel läuft, damit es nicht beschädigt wird.
* Ein laufendes Spiel blockiert keine Änderungen mehr an einem anderen mit ähnlichem Namen, etwa Portal und Portal 2.
* Ein Upscaler lässt sich auch dann ändern oder entfernen, wenn die Steam-Daten des Spiels beschädigt sind.
* Unter Windows lässt sich ein Upscaler auch nach einem Spiel-Update entfernen.
* Wenn Panel de Control die Qualität des Upscalers festlegt, weist es jetzt darauf hin, dass eine Änderung im Spiel nichts bewirkt.
* Beim Ausschalten des HUD von Panel de Control verschwindet auch das von Steam, das manchmal auf dem Bildschirm blieb.
* HUD v2 weist darauf hin, dass es nur im Spiel zu sehen ist.
* Der Downloadmodus schaltet sich nicht mehr von selbst ab, wenn ein Stick beim Loslassen nicht ganz in die Mitte zurückkehrt.
* Das JSAUX-Pixel-Panel geht beim Ruhezustand, Herunterfahren und Neustart aus.
* Auf dem Retroid Pocket Duo mit Armada wird der untere Bildschirm nicht mehr gedreht dargestellt.
* Die Suche nach Updates schlägt nicht mehr fehl, wenn GitHub die Anfragen deiner Verbindung begrenzt.
* Nach einem Update ändern nicht mehr mehrere Kopien von Panel de Control gleichzeitig Watt und Lüfter.
* Eine ältere Kopie von Panel de Control in einem anderen Ordner wird automatisch deaktiviert.
* Berichte enthalten mehr Daten, damit sich Fehler schneller finden lassen.

### Português (Brasil)

* No Steam Deck, ao fechar um jogo com limite de watts próprio, o console volta ao seu limite geral. Antes, podia ficar com o do jogo.
* No Steam Deck, o Panel de Control agora consegue mudar os watts depois que você liga o console. Antes, isso só funcionava depois de abrir o menu de desempenho da Steam.
* No Steam Deck, um erro ao salvar os limites avançados de watts não impede mais de mudá-los de novo.
* Ao arrastar a barra de watts, o último valor escolhido sempre é aplicado.
* Se você mudar os watts e logo em seguida fechar o menu ou abrir um jogo, a mudança não se perde mais.
* No ROG Ally, voltar às ventoinhas automáticas não faz mais o consumo passar do seu limite.
* No ROG Ally com Handheld Daemon, os watts que você escolheu são aplicados ao ligar o console. Antes, às vezes eram ignorados.
* Nos ajustes de watts, o boost mostra o valor mínimo que o seu console aceita.
* O Legion Go 2 e alguns Legion Go S não deixam mudar os watts com 20% de bateria ou menos. Agora aparece um aviso, e o seu limite é aplicado assim que possível.
* Se um Legion Go recusar uma mudança de watts, o Panel de Control verifica se o limite anterior voltou.
* No primeiro Legion Go, aparece um aviso se o Secure Boot bloquear a sua curva de ventoinha.
* No OneXPlayer 3, se você desbloquear o limite de watts, o máximo passa de 45 para 40 W. É o que o fabricante indica.
* O Auto-TDP para de aumentar os watts quando não ganha mais FPS.
* Ao desligar o Auto-TDP dentro de um jogo, os seus watts manuais voltam.
* Com o Auto-TDP ligado e nenhum jogo aberto, se outro programa baixar os watts, o Panel de Control os restaura.
* Ao mudar os ajustes do Auto-TDP, o estado do carregador e o limite de watts na tela são os atuais.
* O Panel de Control não trava mais por alguns segundos em consoles que demoram a responder.
* Jogos instalados na versão de Linux agora podem usar upscalers. O Panel de Control muda para a versão de Windows, e você pode voltar quando quiser.
* O Lossless Scaling agora gera frames nos jogos em que você usa o Mako só para upscaling.
* O Mako pode ser ativado de novo nos jogos em que dava erro ao salvar as opções de inicialização.
* Se sobrarem restos do Mako nas opções de inicialização de um jogo, o botão para removê-los agora apaga todos.
* Se você usa o Mako com uma meta de FPS, não aparece mais um multiplicador de frames que não está em uso.
* Os jogos que não são da Steam voltam a mostrar a etiqueta do Mako na capa.
* O FSR 4 agora funciona em Octopath Traveler.
* Em Little Nightmares, um aviso explica que o FSR precisa de uma resolução 16:9.
* No Linux, os mods de Sparking! ZERO, Rogue Trader e GTA IV continuam disponíveis mesmo que o jogo seja atualizado.
* O Luma pode ser instalado de novo nos jogos de Unreal Engine compatíveis, em Dishonored 2 e em Watch Dogs 2.
* O Panel de Control agora encontra os jogos guardados em um segundo cartão de memória ou em um que você acabou de trocar.
* Se um jogo estiver em um segundo cartão de memória, agora você pode escolher o executável manualmente.
* Os jogos que você adicionou à Steam com símbolos como & no nome do arquivo agora podem usar Mako, Lossless Scaling e os upscalers.
* Ao editar as opções de inicialização de um jogo, o editor não trava mais ao salvar nem perde alterações.
* Não é mais possível mudar ou remover um upscaler com o jogo aberto, para não danificá-lo.
* Um jogo aberto não bloqueia mais as mudanças em outro de nome parecido, como Portal e Portal 2.
* Dá para mudar ou remover um upscaler mesmo que os dados do jogo na Steam estejam danificados.
* No Windows, dá para remover um upscaler mesmo que o jogo tenha sido atualizado.
* Se o Panel de Control define a qualidade do upscaler, agora ele avisa que mudá-la dentro do jogo não tem efeito.
* Ao desligar o HUD do Panel de Control, o da Steam também some. Antes, às vezes ele ficava na tela.
* O HUD v2 avisa que só aparece dentro de um jogo.
* O Modo de download não desliga mais sozinho se um analógico não voltar bem ao centro quando você o solta.
* O painel JSAUX Pixel apaga ao suspender, desligar ou reiniciar.
* No Retroid Pocket Duo com Armada, a tela de baixo não aparece mais girada.
* A busca por atualizações não falha mais quando o GitHub limita as consultas da sua conexão.
* Depois de atualizar, não ficam mais várias cópias do Panel de Control mudando os watts e as ventoinhas ao mesmo tempo.
* Uma cópia antiga do Panel de Control em outra pasta é desativada automaticamente.
* Os relatórios incluem mais dados para encontrar os problemas mais rápido.

### Français

* Sur Steam Deck, quand tu fermes un jeu qui a sa propre limite de watts, la console revient à ta limite générale. Avant, elle pouvait garder celle du jeu.
* Sur Steam Deck, Panel de Control peut maintenant changer les watts après l’allumage de la console. Avant, il fallait d’abord ouvrir le menu de performances de Steam.
* Sur Steam Deck, une erreur à l’enregistrement des limites avancées de watts n’empêche plus de les modifier à nouveau.
* Quand tu fais glisser la barre des watts, la dernière valeur choisie s’applique toujours.
* Si tu changes les watts puis fermes aussitôt le menu ou lances un jeu, le changement n’est plus perdu.
* Sur la ROG Ally, revenir aux ventilateurs automatiques ne fait plus dépasser ta limite de watts.
* Sur la ROG Ally avec Handheld Daemon, les watts choisis s’appliquent à l’allumage de la console. Avant, ils étaient parfois ignorés.
* Dans les réglages des watts, le boost affiche la valeur minimale acceptée par ta console.
* La Legion Go 2 et certaines Legion Go S ne permettent pas de changer les watts à 20 % de batterie ou moins. Un message te prévient maintenant, et ta limite s’applique dès que possible.
* Si une Legion Go refuse un changement de watts, Panel de Control vérifie que la limite précédente est bien rétablie.
* Sur la première Legion Go, un message te prévient si Secure Boot bloque ta courbe de ventilateur.
* Sur la OneXPlayer 3, si tu débloques la limite de watts, le maximum passe de 45 à 40 W. C’est ce qu’indique le fabricant.
* Auto-TDP arrête d’augmenter les watts quand il ne gagne plus de FPS.
* Quand tu désactives Auto-TDP en jeu, tes watts manuels reviennent.
* Avec Auto-TDP activé et aucun jeu ouvert, si un autre programme baisse tes watts, Panel de Control les rétablit.
* Quand tu changes les réglages d’Auto-TDP, l’état du chargeur et la limite de watts affichés sont bien ceux du moment.
* Panel de Control ne se bloque plus quelques secondes sur les consoles lentes à répondre.
* Les jeux installés dans leur version Linux peuvent maintenant utiliser les upscalers. Panel de Control passe à la version Windows, et tu peux revenir en arrière quand tu veux.
* Lossless Scaling génère maintenant des images dans les jeux où tu utilises Mako seulement pour l’upscaling.
* Mako peut être réactivé dans les jeux où l’enregistrement des options de lancement échouait.
* S’il reste des traces de Mako dans les options de lancement d’un jeu, le bouton pour les retirer les efface maintenant toutes.
* Si tu utilises Mako avec un objectif de FPS, un multiplicateur d’images inutilisé ne s’affiche plus.
* Les jeux hors Steam affichent de nouveau l’étiquette Mako sur leur jaquette.
* FSR 4 fonctionne maintenant dans Octopath Traveler.
* Pour Little Nightmares, un message précise que FSR a besoin d’une résolution 16:9.
* Sous Linux, les mods de Sparking! ZERO, Rogue Trader et GTA IV restent disponibles après une mise à jour du jeu.
* Luma peut de nouveau être installé dans les jeux Unreal Engine compatibles, Dishonored 2 et Watch Dogs 2.
* Panel de Control trouve maintenant les jeux stockés sur une deuxième carte mémoire ou sur une carte que tu viens de changer.
* Si un jeu se trouve sur une deuxième carte mémoire, tu peux maintenant choisir son exécutable à la main.
* Les jeux ajoutés à Steam à la main avec des symboles comme & dans le nom du fichier peuvent maintenant utiliser Mako, Lossless Scaling et les upscalers.
* Quand tu modifies les options de lancement d’un jeu, l’éditeur ne se bloque plus à l’enregistrement et ne perd plus de modifications.
* Un upscaler ne peut plus être modifié ou retiré pendant que le jeu tourne, pour ne pas l’abîmer.
* Un jeu ouvert ne bloque plus les changements sur un autre au nom proche, comme Portal et Portal 2.
* Un upscaler peut être modifié ou retiré même si les données du jeu dans Steam sont endommagées.
* Sous Windows, un upscaler peut être retiré même si le jeu a été mis à jour.
* Si Panel de Control fixe la qualité de l’upscaler, il te prévient maintenant que la changer dans le jeu n’a aucun effet.
* Quand tu éteins le HUD de Panel de Control, celui de Steam disparaît aussi. Avant, il restait parfois à l’écran.
* Le HUD v2 précise qu’il ne s’affiche que dans un jeu.
* Le Mode téléchargement ne s’éteint plus tout seul si un stick ne revient pas bien au centre quand tu le relâches.
* Le panneau JSAUX Pixel s’éteint à la mise en veille, à l’arrêt et au redémarrage.
* Sur la Retroid Pocket Duo avec Armada, l’écran du bas ne s’affiche plus tourné.
* La recherche de mises à jour n’échoue plus quand GitHub limite les requêtes de ta connexion.
* Après une mise à jour, plusieurs copies de Panel de Control ne changent plus les watts et les ventilateurs en même temps.
* Une ancienne copie de Panel de Control dans un autre dossier est désactivée automatiquement.
* Les rapports contiennent plus de données pour trouver les problèmes plus vite.

## [0.119.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.118.1...panel-de-control-v0.119.0) (2026-12-25)

### Español

* En Linux, los temas compatibles pueden dejar un juego en pausa mientras abres otro. Al volver, lo encuentras donde lo dejaste. Los juegos en línea se desconectan mientras están en pausa.
* Algunos juegos ya no se cierran solos cuando un tema los pausa y dejas un menú abierto un buen rato.
* La pausa y el cierre forzado de juegos funcionan también con Steam instalado como Flatpak.
* Si cierras desde Steam un juego que está en pausa, se cierra enseguida.
* Si Panel de Control se cierra de golpe con un juego en pausa, el juego vuelve a funcionar cuando Panel de Control arranca de nuevo.

### English

* On Linux, compatible themes can leave a game paused while you open another one. When you come back, it is right where you left it. Online games disconnect while they are paused.
* Some games no longer close on their own when a theme pauses them and you leave a menu open for a while.
* Pausing and force closing games also work when Steam is installed as a Flatpak.
* If you close a paused game from Steam, it closes right away.
* If Panel de Control closes unexpectedly with a game paused, the game runs again once Panel de Control starts back up.

### Italiano

* Su Linux, i temi compatibili possono lasciare un gioco in pausa mentre ne apri un altro. Quando torni, lo ritrovi dove l’avevi lasciato. I giochi online si disconnettono mentre sono in pausa.
* Alcuni giochi non si chiudono più da soli quando un tema li mette in pausa e lasci un menu aperto a lungo.
* La pausa e la chiusura forzata dei giochi funzionano anche con Steam installato come Flatpak.
* Se chiudi da Steam un gioco in pausa, si chiude subito.
* Se Panel de Control si chiude all’improvviso con un gioco in pausa, il gioco riprende a funzionare quando Panel de Control si riavvia.

### Deutsch

* Unter Linux können kompatible Themes ein Spiel pausiert lassen, während du ein anderes öffnest. Wenn du zurückkommst, geht es genau dort weiter. Online-Spiele verlieren die Verbindung, solange sie pausiert sind.
* Manche Spiele schließen sich nicht mehr von selbst, wenn ein Theme sie pausiert und du ein Menü länger offen lässt.
* Das Pausieren und das erzwungene Schließen von Spielen funktionieren auch, wenn Steam als Flatpak installiert ist.
* Wenn du ein pausiertes Spiel über Steam schließt, wird es sofort beendet.
* Wenn Panel de Control unerwartet beendet wird, während ein Spiel pausiert ist, läuft das Spiel weiter, sobald Panel de Control wieder startet.

### Português (Brasil)

* No Linux, temas compatíveis podem deixar um jogo em pausa enquanto você abre outro. Quando você volta, ele está onde você deixou. Jogos online se desconectam enquanto estão em pausa.
* Alguns jogos não fecham mais sozinhos quando um tema os pausa e você deixa um menu aberto por um bom tempo.
* A pausa e o fechamento forçado de jogos também funcionam com a Steam instalada como Flatpak.
* Se você fechar pela Steam um jogo que está em pausa, ele fecha na hora.
* Se o Panel de Control fechar de repente com um jogo em pausa, o jogo volta a funcionar quando o Panel de Control iniciar de novo.

### Français

* Sous Linux, les thèmes compatibles peuvent laisser un jeu en pause pendant que tu en ouvres un autre. À ton retour, tu le retrouves là où tu l’avais laissé. Les jeux en ligne se déconnectent tant qu’ils sont en pause.
* Certains jeux ne se ferment plus tout seuls quand un thème les met en pause et que tu laisses un menu ouvert longtemps.
* La pause et la fermeture forcée des jeux fonctionnent aussi avec Steam installé en Flatpak.
* Si tu fermes depuis Steam un jeu en pause, il se ferme aussitôt.
* Si Panel de Control se ferme brusquement avec un jeu en pause, le jeu reprend dès que Panel de Control redémarre.

## [0.118.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.118.0...panel-de-control-v0.118.1) (2026-12-22)

### Español

* Panel de Control vuelve a poder actualizarse. Las versiones 0.117.0 y 0.118.0 salieron sin el archivo de instalación, así que esta trae también todas sus novedades.

### English

* Panel de Control can be updated again. Versions 0.117.0 and 0.118.0 came out without their install file, so this one also brings everything new in them.

### Italiano

* Panel de Control si può aggiornare di nuovo. Le versioni 0.117.0 e 0.118.0 sono uscite senza il file di installazione, quindi questa include anche tutte le loro novità.

### Deutsch

* Panel de Control lässt sich wieder aktualisieren. Die Versionen 0.117.0 und 0.118.0 erschienen ohne Installationsdatei, deshalb enthält diese auch alle ihre Neuerungen.

### Português (Brasil)

* O Panel de Control voltou a poder ser atualizado. As versões 0.117.0 e 0.118.0 saíram sem o arquivo de instalação, então esta também traz todas as novidades delas.

### Français

* Panel de Control peut de nouveau être mis à jour. Les versions 0.117.0 et 0.118.0 sont sorties sans leur fichier d’installation, celle-ci apporte donc aussi toutes leurs nouveautés.

## [0.118.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.117.0...panel-de-control-v0.118.0) (2026-12-22)

### Español

* Lossless Scaling 4 funciona ahora con lsfg-vk, igual que Lossless Scaling 3.1. Puedes pasar de uno a otro con el juego abierto, sin reiniciarlo.
* Los juegos que ya tenías con Lossless Scaling 4 muestran Reactivar Lossless Scaling 4. Al pulsarlo conservan el multiplicador y la calidad de generación. Si usabas el modo adaptativo, se queda en su multiplicador máximo.
* Si tu copia de Lossless Scaling aún no trae LSFG 4, el juego usa LSFG 3.1 hasta que Steam la actualice, y su página te lo dice.
* El volumen ya no salta al 100 % si Panel de Control se reinicia o se cierra mientras se activa el ecualizador. Si lo bajas durante el cambio, se queda donde lo dejaste.
* Grabar el sonido con el ecualizador activado ya no hace que parezca desconectado.
* En Ambiente, si falla el tráiler suena la música del juego, y si falla la música suena el tráiler. Lo que ha fallado se vuelve a intentar más tarde sin que cambies de juego.
* La música de Ambiente vuelve sola si su reproductor se cierra.
* El tráiler de un juego ya no se queda en pantalla al pasar a otro que no tiene fondo.

### English

* Lossless Scaling 4 now runs on lsfg-vk, just like Lossless Scaling 3.1. You can switch between them with the game open, without restarting it.
* Games you already had on Lossless Scaling 4 show Turn Lossless Scaling 4 back on. Select it and they keep their multiplier and generation quality. If you used adaptive mode, the game stays on its maximum multiplier.
* If your copy of Lossless Scaling doesn't have LSFG 4 yet, the game uses LSFG 3.1 until Steam updates it, and its page tells you.
* The volume no longer jumps to 100% if Panel de Control restarts or closes while the equalizer is turning on. If you lower it during the change, it stays where you left it.
* Recording sound with the equalizer on no longer makes it look disconnected.
* In Ambient, you hear the game music if the trailer fails, and the trailer if the music fails. Whatever failed is tried again later without you changing games.
* Ambient music comes back on its own if its player closes.
* A game's trailer no longer stays on screen when you move to another game that has no background.

### Italiano

* Lossless Scaling 4 ora funziona con lsfg-vk, proprio come Lossless Scaling 3.1. Puoi passare dall’uno all’altro con il gioco aperto, senza riavviarlo.
* I giochi che avevi già con Lossless Scaling 4 mostrano Riattiva Lossless Scaling 4. Premendolo mantengono il moltiplicatore e la qualità di generazione. Se usavi la modalità adattiva, il gioco resta sul moltiplicatore massimo.
* Se la tua copia di Lossless Scaling non ha ancora LSFG 4, il gioco usa LSFG 3.1 finché Steam non la aggiorna, e la sua pagina te lo dice.
* Il volume non salta più al 100% se Panel de Control si riavvia o si chiude mentre l’equalizzatore si attiva. Se lo abbassi durante il cambio, resta dove l’hai lasciato.
* Registrare l’audio con l’equalizzatore attivo non lo fa più sembrare scollegato.
* In Atmosfera, se il trailer non funziona senti la musica del gioco, e se non funziona la musica senti il trailer. Ciò che non ha funzionato viene ritentato più tardi senza cambiare gioco.
* La musica di Atmosfera riparte da sola se il suo lettore si chiude.
* Il trailer di un gioco non resta più sullo schermo quando passi a un altro che non ha uno sfondo.

### Deutsch

* Lossless Scaling 4 läuft jetzt mit lsfg-vk, genau wie Lossless Scaling 3.1. Du kannst bei laufendem Spiel zwischen beiden wechseln, ohne es neu zu starten.
* Spiele, die du schon mit Lossless Scaling 4 genutzt hast, zeigen Lossless Scaling 4 wieder aktivieren. Wenn du darauf drückst, behalten sie Multiplikator und Generierungsqualität. Falls du den adaptiven Modus genutzt hast, bleibt das Spiel beim höchsten Multiplikator.
* Wenn deine Version von Lossless Scaling noch kein LSFG 4 hat, nutzt das Spiel LSFG 3.1, bis Steam sie aktualisiert. Das steht dann auf der Seite des Spiels.
* Die Lautstärke springt nicht mehr auf 100 %, wenn Panel de Control neu startet oder geschlossen wird, während sich der Equalizer einschaltet. Wenn du sie dabei leiser stellst, bleibt sie so.
* Wenn du bei aktivem Equalizer Ton aufnimmst, wirkt er nicht mehr wie getrennt.
* In Ambiente hörst du die Musik des Spiels, wenn der Trailer ausfällt, und den Trailer, wenn die Musik ausfällt. Was ausgefallen ist, wird später erneut versucht, ohne dass du das Spiel wechselst.
* Die Musik von Ambiente kommt von selbst zurück, wenn ihr Player geschlossen wird.
* Der Trailer eines Spiels bleibt nicht mehr auf dem Bildschirm, wenn du zu einem Spiel ohne Hintergrund wechselst.

### Português (Brasil)

* O Lossless Scaling 4 agora funciona com o lsfg-vk, assim como o Lossless Scaling 3.1. Você pode passar de um para o outro com o jogo aberto, sem reiniciar.
* Os jogos que você já tinha com o Lossless Scaling 4 mostram Reativar Lossless Scaling 4. Ao apertar, eles mantêm o multiplicador e a qualidade da geração. Se você usava o modo adaptativo, o jogo fica no multiplicador máximo.
* Se a sua cópia do Lossless Scaling ainda não tem o LSFG 4, o jogo usa o LSFG 3.1 até a Steam atualizá-la, e a página do jogo avisa.
* O volume não pula mais para 100% se o Panel de Control reiniciar ou fechar enquanto o equalizador é ativado. Se você abaixar o volume durante a mudança, ele fica onde você deixou.
* Gravar o som com o equalizador ligado não faz mais ele parecer desconectado.
* No Ambiente, se o trailer falhar toca a música do jogo, e se a música falhar toca o som do trailer. O que falhou é tentado de novo mais tarde sem você trocar de jogo.
* A música do Ambiente volta sozinha se o player dela fechar.
* O trailer de um jogo não fica mais na tela quando você passa para outro que não tem fundo.

### Français

* Lossless Scaling 4 fonctionne maintenant avec lsfg-vk, comme Lossless Scaling 3.1. Tu peux passer de l’un à l’autre avec le jeu ouvert, sans le redémarrer.
* Les jeux que tu avais déjà avec Lossless Scaling 4 affichent Réactiver Lossless Scaling 4. En appuyant dessus, ils gardent leur multiplicateur et leur qualité de génération. Si tu utilisais le mode adaptatif, le jeu reste sur son multiplicateur maximal.
* Si ta copie de Lossless Scaling n’a pas encore LSFG 4, le jeu utilise LSFG 3.1 jusqu’à ce que Steam la mette à jour, et sa page te l’indique.
* Le volume ne saute plus à 100 % si Panel de Control redémarre ou se ferme pendant l’activation de l’égaliseur. Si tu le baisses pendant le changement, il reste où tu l’as laissé.
* Enregistrer le son avec l’égaliseur activé ne le fait plus paraître déconnecté.
* Dans Ambiance, si la bande-annonce échoue tu entends la musique du jeu, et si la musique échoue tu entends la bande-annonce. Ce qui a échoué est relancé plus tard sans que tu changes de jeu.
* La musique d’Ambiance revient toute seule si son lecteur se ferme.
* La bande-annonce d’un jeu ne reste plus à l’écran quand tu passes à un autre qui n’a pas de fond.

## [0.117.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.116.1...panel-de-control-v0.117.0) (2026-12-22)

### Español

* MHGU Recomp, la versión para PC de Monster Hunter Generations Ultimate, ya puede usar FSR 4.1.2 en lugar de FSR 3.1 si tu gráfica es compatible. Entra en Escaladores, abre el juego, elige la calidad y actívalo. Necesitas la versión de Windows del recomp.
* Desde la ficha de MHGU Recomp puedes instalar el Pack HD de PixelCover, con texturas e interfaz en alta resolución y los botones de Xbox. Se abre la página del autor para que lo descargues y, cuando termina, se instala solo. También puedes quitarlo desde ahí.

### English

* MHGU Recomp, the PC version of Monster Hunter Generations Ultimate, can now use FSR 4.1.2 instead of FSR 3.1 if your graphics card supports it. Go to Upscalers, open the game, pick the quality and turn it on. You need the Windows version of the recomp.
* You can install PixelCover's HD Pack from the MHGU Recomp page, with high resolution textures and interface and Xbox buttons. The author's page opens so you can download it, and once it finishes it installs on its own. You can remove it from there too.

### Italiano

* MHGU Recomp, la versione PC di Monster Hunter Generations Ultimate, ora può usare FSR 4.1.2 al posto di FSR 3.1 se la tua scheda grafica è compatibile. Vai in Upscaler, apri il gioco, scegli la qualità e attivalo. Ti serve la versione Windows del recomp.
* Dalla scheda di MHGU Recomp puoi installare il Pack HD di PixelCover, con texture e interfaccia in alta risoluzione e i pulsanti Xbox. Si apre la pagina dell’autore per scaricarlo e, quando il download finisce, si installa da solo. Da lì puoi anche rimuoverlo.

### Deutsch

* MHGU Recomp, die PC-Version von Monster Hunter Generations Ultimate, kann jetzt FSR 4.1.2 statt FSR 3.1 nutzen, wenn deine Grafikkarte es unterstützt. Geh zu Upscaler, öffne das Spiel, wähle die Qualität und schalte es ein. Du brauchst die Windows-Version des Recomps.
* Auf der Seite von MHGU Recomp kannst du das HD-Pack von PixelCover installieren, mit hochauflösenden Texturen, hochauflösender Oberfläche und Xbox-Tasten. Die Seite des Autors öffnet sich, damit du es herunterladen kannst. Danach wird es von selbst installiert. Du kannst es dort auch wieder entfernen.

### Português (Brasil)

* O MHGU Recomp, a versão para PC de Monster Hunter Generations Ultimate, agora pode usar o FSR 4.1.2 no lugar do FSR 3.1 se a sua placa de vídeo for compatível. Entre em Upscalers, abra o jogo, escolha a qualidade e ative. Você precisa da versão para Windows do recomp.
* Na página do MHGU Recomp você pode instalar o Pack HD do PixelCover, com texturas e interface em alta resolução e os botões do Xbox. A página do autor abre para você baixar e, quando o download termina, ele se instala sozinho. Você também pode remover por ali.

### Français

* MHGU Recomp, la version PC de Monster Hunter Generations Ultimate, peut maintenant utiliser FSR 4.1.2 à la place de FSR 3.1 si ta carte graphique est compatible. Va dans Upscalers, ouvre le jeu, choisis la qualité et active-le. Il te faut la version Windows du recomp.
* Depuis la fiche de MHGU Recomp, tu peux installer le Pack HD de PixelCover, avec des textures et une interface en haute résolution et les boutons Xbox. La page de l’auteur s’ouvre pour que tu le télécharges et, une fois le téléchargement terminé, il s’installe tout seul. Tu peux aussi le retirer depuis cette fiche.

## [0.116.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.116.0...panel-de-control-v0.116.1) (2026-12-22)

### Español

* FSR 4 vuelve a instalarse en Monster Hunter: World. La instalación se quedaba en las dependencias y no llegaba a terminar.
* En MangoHud puedes elegir por separado el color de la etiqueta FPS y el del número. Los HUD que ya tenías se ven igual hasta que los cambies.
* El HUD ya no dice que un cambio está guardado cuando no se ha podido guardar.
* Al activar o quitar el ecualizador en un equipo de sonido multicanal, cada altavoz conserva su nivel de volumen.
* El fondo que has fijado en Ambiente aparece aunque Inicio tarde en cargar.
* Si la descarga de Eclipse termina con el juego abierto, ciérralo y pulsa Reintentar. Ya no hace falta volver a descargarla.
* Los mods en RAR se abren con una herramienta compatible de tu sistema. Si no hay ninguna, Panel de Control te lo dice y te recomienda buscar la versión ZIP o 7z.
* Las tarjetas del menú principal mantienen las esquinas redondeadas al pasar de una a otra.

### English

* FSR 4 installs again in Monster Hunter: World. Setup used to get stuck on the dependencies and never finish.
* In MangoHud you can pick separate colours for the FPS label and the number. The HUDs you already had look the same until you change them.
* The HUD no longer says a change is saved when it couldn't be saved.
* When you turn the equalizer on or off with a multichannel sound system, each speaker keeps its volume level.
* The background you pinned in Ambient shows up even if Home takes a while to load.
* If the Eclipse download finishes while the game is open, close the game and press Try again. You no longer need to download it again.
* RAR mods open with a compatible tool on your system. If there isn't one, Panel de Control tells you and suggests looking for the ZIP or 7z version.
* The cards in the main menu keep their rounded corners as you move between them.

### Italiano

* FSR 4 si installa di nuovo in Monster Hunter: World. L’installazione restava ferma sulle dipendenze e non finiva mai.
* In MangoHud puoi scegliere colori diversi per l’etichetta FPS e per il numero. Gli HUD che avevi già restano uguali finché non li modifichi.
* L’HUD non dice più che una modifica è salvata quando non è stato possibile salvarla.
* Quando attivi o disattivi l’equalizzatore con un impianto audio multicanale, ogni altoparlante mantiene il suo volume.
* Lo sfondo che hai fissato in Atmosfera appare anche se la Home ci mette un po’ a caricarsi.
* Se il download di Eclipse finisce mentre il gioco è aperto, chiudi il gioco e premi Riprova. Non serve più scaricarlo di nuovo.
* Le mod in RAR si aprono con uno strumento compatibile del tuo sistema. Se non ce n’è nessuno, Panel de Control te lo dice e ti consiglia di cercare la versione ZIP o 7z.
* Le schede del menu principale mantengono gli angoli arrotondati quando passi da una all’altra.

### Deutsch

* FSR 4 lässt sich in Monster Hunter: World wieder installieren. Die Installation blieb bei den Abhängigkeiten hängen und wurde nie fertig.
* In MangoHud kannst du die Farbe der FPS-Beschriftung und die der Zahl getrennt wählen. Deine bisherigen HUDs sehen gleich aus, bis du sie änderst.
* Das HUD meldet eine Änderung nicht mehr als gespeichert, wenn sie nicht gespeichert werden konnte.
* Wenn du den Equalizer bei einer Mehrkanalanlage ein- oder ausschaltest, behält jeder Lautsprecher seine Lautstärke.
* Der Hintergrund, den du in Ambiente angeheftet hast, erscheint auch dann, wenn die Startseite länger zum Laden braucht.
* Wenn der Download von Eclipse fertig wird, während das Spiel läuft, beende das Spiel und drücke Erneut versuchen. Du musst die Datei nicht noch einmal herunterladen.
* RAR-Mods werden mit einem passenden Programm auf deinem System geöffnet. Gibt es keins, sagt dir Panel de Control Bescheid und empfiehlt dir die ZIP- oder 7z-Version.
* Die Karten im Hauptmenü behalten ihre abgerundeten Ecken, wenn du zwischen ihnen wechselst.

### Português (Brasil)

* O FSR 4 volta a ser instalado em Monster Hunter: World. A instalação ficava parada nas dependências e não terminava.
* No MangoHud você pode escolher cores separadas para o rótulo FPS e para o número. Os HUDs que você já tinha continuam iguais até você mudar.
* O HUD não diz mais que uma mudança foi salva quando não foi possível salvar.
* Ao ligar ou desligar o equalizador em um sistema de som multicanal, cada alto-falante mantém o seu volume.
* O fundo que você fixou no Ambiente aparece mesmo que o Início demore para carregar.
* Se o download do Eclipse terminar com o jogo aberto, feche o jogo e aperte Tentar de novo. Não é mais preciso baixar outra vez.
* Os mods em RAR são abertos com uma ferramenta compatível do seu sistema. Se não houver nenhuma, o Panel de Control avisa e recomenda procurar a versão ZIP ou 7z.
* Os cartões do menu principal mantêm os cantos arredondados quando você passa de um para outro.

### Français

* FSR 4 s’installe de nouveau dans Monster Hunter: World. L’installation restait bloquée sur les dépendances et ne se terminait jamais.
* Dans MangoHud, tu peux choisir séparément la couleur du libellé FPS et celle du nombre. Les HUD que tu avais déjà restent identiques tant que tu ne les modifies pas.
* Le HUD n’indique plus qu’une modification est enregistrée quand elle n’a pas pu l’être.
* Quand tu actives ou désactives l’égaliseur avec une installation audio multicanal, chaque enceinte garde son volume.
* Le fond que tu as épinglé dans Ambiance apparaît même si l’Accueil met du temps à charger.
* Si le téléchargement d’Eclipse se termine pendant que le jeu est ouvert, ferme le jeu et appuie sur Réessayer. Tu n’as plus besoin de le télécharger à nouveau.
* Les mods en RAR s’ouvrent avec un outil compatible de ton système. S’il n’y en a pas, Panel de Control te le dit et te conseille de chercher la version ZIP ou 7z.
* Les cartes du menu principal gardent leurs coins arrondis quand tu passes de l’une à l’autre.

## [0.116.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.115.0...panel-de-control-v0.116.0) (2026-12-21)

### Español

* Ya puedes generar fotogramas con Lossless Scaling 4. Funciona con Mako 5.9 y tu copia de Lossless Scaling, y aparece en la lista junto a Mako 5.9, Mako 4.6 Lossless y Lossless Scaling 3.1.
* Steam solo instala una versión de Lossless Scaling a la vez. Al elegir una opción, Panel de Control pone la versión que necesita, espera a que se descargue y pasa a ella los juegos que usaban la otra, con su multiplicador y sus ajustes. Los juegos que ya tenías configurados no cambian hasta que elijas otra opción.
* Si cambias la versión de Lossless Scaling desde Steam, la página del juego te lo indica y con Reactivar vuelve a quedar como estaba.
* El HUD puede mostrar el generador con su multiplicador y los FPS base del juego.
* La activación ya no se queda bloqueada cuando el equipo tarda en comprobar tu copia de Lossless Scaling.

### English

* You can now generate frames with Lossless Scaling 4. It runs through Mako 5.9 with your copy of Lossless Scaling, and it sits in the list next to Mako 5.9, Mako 4.6 Lossless and Lossless Scaling 3.1.
* Steam only installs one version of Lossless Scaling at a time. When you pick an option, Panel de Control switches to the version it needs, waits for the download and moves the games that used the other version over to it, keeping their multiplier and settings. Games you already set up stay as they are until you pick another option.
* If you change the Lossless Scaling version in Steam, the game page tells you and lets you turn it back on with one button.
* The HUD can show the generator with its multiplier and the game's base FPS.
* Turning it on no longer gets stuck when your device takes a while to check your copy of Lossless Scaling.

### Italiano

* Ora puoi generare fotogrammi con Lossless Scaling 4. Funziona con Mako 5.9 e la tua copia di Lossless Scaling, e lo trovi nell’elenco accanto a Mako 5.9, Mako 4.6 Lossless e Lossless Scaling 3.1.
* Steam installa una sola versione di Lossless Scaling alla volta. Quando scegli un’opzione, Panel de Control imposta la versione che serve, aspetta il download e ci sposta i giochi che usavano l’altra, mantenendo moltiplicatore e impostazioni. I giochi che avevi già configurato restano come sono finché non scegli un’altra opzione.
* Se cambi la versione di Lossless Scaling da Steam, la pagina del gioco te lo segnala e con Riattiva torna tutto com’era.
* L’HUD può mostrare il generatore con il suo moltiplicatore e gli FPS di base del gioco.
* L’attivazione non si blocca più quando il dispositivo impiega un po’ a controllare la tua copia di Lossless Scaling.

### Deutsch

* Du kannst jetzt Frames mit Lossless Scaling 4 generieren. Es läuft über Mako 5.9 mit deiner Kopie von Lossless Scaling und steht in der Liste neben Mako 5.9, Mako 4.6 Lossless und Lossless Scaling 3.1.
* Steam installiert immer nur eine Version von Lossless Scaling. Wenn du eine Option wählst, stellt Panel de Control die passende Version ein, wartet den Download ab und stellt die Spiele, die die andere Version genutzt haben, mit Multiplikator und Einstellungen darauf um. Spiele, die du schon eingerichtet hast, bleiben unverändert, bis du eine andere Option wählst.
* Wenn du die Version von Lossless Scaling in Steam änderst, zeigt dir die Spielseite das an, und mit einem Tipp ist alles wieder wie vorher.
* Das HUD kann den Generator mit seinem Multiplikator und die Basis-FPS des Spiels anzeigen.
* Das Aktivieren hängt nicht mehr, wenn dein Gerät länger braucht, um deine Kopie von Lossless Scaling zu prüfen.

### Português (Brasil)

* Agora você pode gerar quadros com o Lossless Scaling 4. Ele funciona com o Mako 5.9 e a sua cópia do Lossless Scaling, e aparece na lista ao lado de Mako 5.9, Mako 4.6 Lossless e Lossless Scaling 3.1.
* A Steam instala só uma versão do Lossless Scaling por vez. Quando você escolhe uma opção, o Panel de Control coloca a versão necessária, espera o download e passa para ela os jogos que usavam a outra, mantendo o multiplicador e os ajustes. Os jogos que você já tinha configurado continuam iguais até você escolher outra opção.
* Se você trocar a versão do Lossless Scaling pela Steam, a página do jogo avisa, e com Reativar tudo volta a ficar como estava.
* O HUD pode mostrar o gerador com o multiplicador e os FPS base do jogo.
* A ativação não trava mais quando o aparelho demora para verificar a sua cópia do Lossless Scaling.

### Français

* Tu peux maintenant générer des images avec Lossless Scaling 4. Il passe par Mako 5.9 avec ta copie de Lossless Scaling, et il apparaît dans la liste à côté de Mako 5.9, Mako 4.6 Lossless et Lossless Scaling 3.1.
* Steam n’installe qu’une version de Lossless Scaling à la fois. Quand tu choisis une option, Panel de Control installe la version nécessaire, attend la fin du téléchargement et y bascule les jeux qui utilisaient l’autre, en gardant leur multiplicateur et leurs réglages. Les jeux que tu avais déjà configurés restent tels quels jusqu’à ce que tu choisisses une autre option.
* Si tu changes la version de Lossless Scaling dans Steam, la page du jeu te le signale, et Réactiver remet tout comme avant.
* Le HUD peut afficher le générateur avec son multiplicateur et les FPS de base du jeu.
* L’activation ne reste plus bloquée quand l’appareil met du temps à vérifier ta copie de Lossless Scaling.

## [0.115.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.114.1...panel-de-control-v0.115.0) (2026-12-19)

### Español

* En los temas que te dejan elegir qué aparece en la ficha de cada juego, ahora encontrarás todas esas opciones juntas en Detalles del juego.

### English

* In themes that let you choose what appears on each game page, you’ll now find all those settings together under Game details.

### Italiano

* Nei temi che ti permettono di scegliere cosa mostrare nella scheda di ogni gioco, ora trovi tutte le opzioni riunite in Dettagli del gioco.

### Deutsch

* Bei Themes, in denen du die Spielseite anpassen kannst, findest du jetzt alle Anzeigeoptionen dafür unter Spieldetails.

### Português (Brasil)

* Nos temas que permitem escolher o que aparece na página de cada jogo, agora você encontra todas essas opções em Detalhes do jogo.

### Français

* Dans les thèmes qui te laissent choisir ce qui apparaît sur la fiche de chaque jeu, tu retrouveras désormais toutes ces options dans Détails du jeu.

## [0.114.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.114.0...panel-de-control-v0.114.1) (2026-12-18)

### Español

* He corregido los tirones que se repetían cada pocos instantes en Monster Hunter: World con FSR 4. Si ya lo tenías activado, vuelve a configurar el escalador y reinicia el juego.

### English

* I’ve fixed the frequent stutters in Monster Hunter: World with FSR 4. If you already had FSR 4 enabled, reconfigure the upscaler and restart the game.

### Italiano

* Ho risolto il problema che faceva scattare Monster Hunter: World a intervalli regolari con FSR 4. Se lo avevi già attivato, configura di nuovo l’upscaler e riavvia il gioco.

### Deutsch

* Ich habe die regelmäßigen Ruckler in Monster Hunter: World mit FSR 4 behoben. Wenn du FSR 4 schon aktiviert hattest, richte den Upscaler erneut ein und starte das Spiel neu.

### Português (Brasil)

* Corrigi as travadinhas frequentes em Monster Hunter: World com o FSR 4. Se você já tinha ativado o FSR 4, configure o upscaler de novo e reinicie o jogo.

### Français

* J’ai corrigé les saccades qui revenaient à intervalles réguliers dans Monster Hunter: World avec FSR 4. Si tu avais déjà activé FSR 4, configure à nouveau la mise à l’échelle et redémarre le jeu.

## [0.114.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.113.0...panel-de-control-v0.114.0) (2026-12-18)

### Español

* He mejorado los registros de diagnóstico para que sea más fácil saber qué pasó antes de un fallo.

### English

* I’ve improved the diagnostic logs to make it easier to see what happened before an error.

### Italiano

* Ho migliorato i registri di diagnostica per rendere più facile capire cosa è successo prima di un errore.

### Deutsch

* Ich habe die Diagnoseprotokolle verbessert, damit sich leichter nachvollziehen lässt, was vor einem Fehler passiert ist.

### Português (Brasil)

* Melhorei os registros de diagnóstico para facilitar a identificação do que aconteceu antes de uma falha.

### Français

* J’ai amélioré les journaux de diagnostic pour mieux comprendre ce qui s’est passé avant une erreur.

## [0.113.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.112.0...panel-de-control-v0.113.0) (2026-12-17)

### Español

* Si un juego no se abre desde un tema compatible, el reporte de fallo ayuda a saber si Steam llegó a iniciarlo y si apareció la ventana del juego.
* Mejoras en analíticas de uso.

### English

* If a game won’t open from a supported theme, the bug report helps us check whether Steam started it and whether the game window appeared.
* Improved usage analytics.

### Italiano

* Se un gioco non si apre da un tema compatibile, la segnalazione ci aiuta a capire se Steam lo ha avviato e se è comparsa la finestra del gioco.
* Migliorate le statistiche di utilizzo.

### Deutsch

* Wenn sich ein Spiel über ein unterstütztes Design nicht öffnen lässt, können wir im Fehlerbericht nachsehen, ob Steam es gestartet hat und ob das Spielfenster erschienen ist.
* Verbesserungen bei der Nutzungsanalyse.

### Português (Brasil)

* Se um jogo não abrir em um tema compatível, o relatório de erro nos ajuda a verificar se o Steam iniciou o jogo e se a janela apareceu.
* Melhorias nas análises de uso.

### Français

* Si un jeu ne s’ouvre pas depuis un thème compatible, le rapport de bug nous aide à vérifier si Steam a lancé le jeu et si sa fenêtre est apparue.
* Amélioration des statistiques d’utilisation.

## [0.112.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.111.0...panel-de-control-v0.112.0) (2026-12-17)

### Español

* Mejoras en los logs de rendimiento y nuevas analíticas de uso.

### English

* Improved performance logs and added usage analytics.

### Italiano

* Migliorati i log delle prestazioni e aggiunte le statistiche di utilizzo.

### Deutsch

* Verbesserte Leistungsprotokolle und neue Nutzungsanalyse.

### Português (Brasil)

* Melhorias nos logs de desempenho e novas análises de uso.

### Français

* Amélioration des journaux de performance et ajout de statistiques d’utilisation.

## [0.111.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.110.0...panel-de-control-v0.111.0) (2026-12-16)


### Español

#### Cinco juegos con soporte nuevo en Escaladores

* Monster Hunter: World ya admite FSR 4.1.2. Puedes reparar una instalación anterior sin perder tus ajustes.
* Digimon Story Time Stranger ya admite FSR 4.1.2 y permite ajustar la calidad en partida.
* En Grand Theft Auto IV: The Complete Edition puedes usar FSR 4.1.2 con Vulkan.
* Warhammer 40,000: Rogue Trader ya admite FSR 4.1.2 Lite.
* En DRAGON BALL: Sparking! ZERO puedes usar FSR 4 y generación de frames.
* En GTA IV y Sparking! ZERO, Panel de Control añade y retira los parámetros de Steam automáticamente sin tocar los tuyos.

#### Cuatro juegos revisados en partida

* En Elden Ring se probaron FSR 4.1.2 Lite y la generación de frames ×2 en modo sin conexión.
* Red Dead Redemption 2 ya no combina FSR 2 con Vulkan al reinstalar. Se probó FSR 4.1.2 Lite con Mako ×2.
* Se probó el escalado de Resident Evil 4 Remake. En Windows verás un aviso si faltan archivos.
* En Horizon Zero Dawn Complete Edition se probó DittoSR 0.7.1, sin generación de frames.

#### Escaladores y biblioteca

* En Decky, ocho mods de rendimiento y escalado se instalan directamente desde Escaladores.
* El menú del juego en Steam da acceso a Escaladores y Parámetros de lanzamiento aunque no aparezca Jugar.
* En SteamOS puedes elegir el Proton probado con tu juego y volver al automático incluso después de una actualización.
* Ya puedes elegir DittoSR 0.7.1 en OptiScaler. El indicador ya no lo confunde con FSR.
* El indicador muestra el escalador en uso y ya no arrastra el modelo de la partida anterior.
* Las Radeon RX 9000 dan prioridad a FSR 4.1.2 FP8. También puedes elegir INT8.
* Con Mako 5.5 en Linux puedes elegir Vibrancia, Claridad, Sepia o Blanco y negro para cada juego.
* Mako 5 puede usar el perfil del juego al abrirlo desde Heroic instalado como Flatpak.
* Lossless Scaling recuerda tus ajustes por juego aunque vuelvas a usar otra herramienta.
* Si falla la importación de ajustes de Lossless Scaling, se recuperan los archivos originales.
* Tus parámetros de lanzamiento se conservan aunque Steam no responda.
* En Linux se revisó la detección de AppImage. Unifideck ya no muestra juegos de EA sin instalar como juegos nativos.
* En Windows aparecen los juegos de Xbox registrados y los accesos externos de Steam. Los parámetros largos ya no ocultan otros juegos.
* En Windows se comprueban los archivos de DBSZ y se evitan cambios en copias protegidas o difíciles de distinguir.
* En Halo, el lanzador antitrampas ya no se ofrece como ejecutable para instalar el escalador.

#### Mandos, pantalla y temas

* En Steam Deck puedes asignar capturas o teclas a L4, L5, R4 y R5 por juego o para todos. Steam Input mantiene sus asignaciones.
* Los atajos de Steam Deck siguen funcionando aunque el mando tarde en aparecer al arrancar.
* En ZOTAC ZONE vuelve a funcionar el botón trasero izquierdo sin cambiar la asignación del derecho.
* En Legion Go 2 con SteamOS, Panel de Control intenta recuperar el mando si no aparece al arrancar.
* Si activaste el HDR solo para un juego, al salir vuelves a SDR aunque la pantalla tarde en responder.
* Si Steam ofrece brillo adaptativo, puedes desactivarlo junto al control de brillo para conservar el nivel manual al reiniciar.
* Si ajustas el brillo mientras se enciende la pantalla en Modo Descarga, se respeta el nuevo nivel durante esa sesión.
* La opción seleccionada en el menú rápido ya no queda fuera de la pantalla al cargar otras tarjetas.
* Corregida la pantalla negra al volver al menú rápido tras activar Duo. En Duo 0.9.0, personalizar Inicio ya no lo recarga.
* Si desaparece el minirreproductor flotante de Ambiente, el mando vuelve a controlar Steam y la reproducción continúa.
* Si ves dos indicadores de rendimiento, puedes quitar MangoHud solo de ese juego sin perder los demás parámetros.
* La Game Bar aclara que los temas cambian el teclado de Steam, no el de Windows.

#### Ventiladores, consumo y batería

* Cada punto de la curva del ventilador se mueve por separado, incluso si hay varios superpuestos.
* Si conectas una gráfica AMD externa, el monitor y la curva usan la temperatura de la portátil cuando pueden distinguir ambas GPU.
* En Steam Deck, SteamOS recupera el control si el ventilador pasa seis segundos parado cuando debería girar.
* En la Legion Go original, el sistema recupera el control si el ventilador sigue a altas revoluciones con la consola fría.
* Al desactivar o desinstalar Panel de Control, lo primero es devolver al sistema el control de los ventiladores y la potencia.
* Con TDP manual, Boost muestra el pico de consumo de la partida y el límite sostenido de ese momento en equipos compatibles.
* En OneXFly F1 Pro, Auto-TDP puede usar el consumo medido de la APU si al arrancar no se pueden leer los límites de potencia.
* En equipos Snapdragon puedes borrar el límite de carga guardado si el sistema deja de reconocerlo.
* Los informes incluyen más datos sobre brillo, HDR, ventiladores y cierres de Steam, incluso después de reiniciar.

### English

#### Five games added to Upscalers

* Monster Hunter: World now supports FSR 4.1.2. You can repair an older install without losing your settings.
* Digimon Story Time Stranger now supports FSR 4.1.2 and in-game quality settings.
* Grand Theft Auto IV: The Complete Edition now supports FSR 4.1.2 with Vulkan.
* Warhammer 40,000: Rogue Trader now supports FSR 4.1.2 Lite.
* DRAGON BALL: Sparking! ZERO supports FSR 4 and frame generation.
* For GTA IV and Sparking! ZERO, Panel de Control automatically adds and removes the Steam launch options it needs without changing yours.

#### Four games retested in gameplay

* Elden Ring was tested offline with FSR 4.1.2 Lite and ×2 frame generation.
* After a reinstall, Panel de Control no longer enables FSR 2 over Vulkan in Red Dead Redemption 2. FSR 4.1.2 Lite was tested with Mako ×2.
* Resident Evil 4 Remake upscaling was tested. On Windows, Panel de Control flags missing files.
* Horizon Zero Dawn Complete Edition was tested with DittoSR 0.7.1 without frame generation.

#### Upscalers and Library

* On Decky, eight performance and upscaling mods can now be installed directly from Upscalers.
* You can open Upscalers and Launch Options from the Steam game menu even when Play is missing.
* On SteamOS, you can choose the Proton version tested with your game and switch back to automatic even after an update.
* DittoSR 0.7.1 is available in OptiScaler. The indicator no longer mistakes it for FSR.
* The indicator shows the upscaler in use and no longer carries over the previous session’s model.
* Radeon RX 9000 cards default to FSR 4.1.2 FP8. INT8 is still available.
* With Mako 5.5 on Linux, you can choose Vibrance, Clarity, Sepia or Black and white per game.
* Mako 5 can use your game profile when you launch a game through the Flatpak version of Heroic.
* Lossless Scaling remembers your settings for each game even if you switch back to another tool.
* If importing Lossless Scaling settings fails, the original files are restored.
* Your launch options are kept even if Steam doesn’t respond.
* AppImage detection was checked on Linux. Uninstalled EA games from Unifideck no longer appear as native games.
* Windows now lists registered Xbox games and non-Steam shortcuts. Long launch options no longer hide other games.
* On Windows, Panel de Control checks DBSZ files and skips protected installs or copies it can’t tell apart.
* In Halo, the anti-cheat launcher is no longer offered as a target for upscaler installation.

#### Controllers, display and themes

* On Steam Deck, you can assign screenshots or keys to L4, L5, R4 and R5 globally or per game. Steam Input keeps its bindings.
* Steam Deck shortcuts work even if the controller takes a while to appear at startup.
* On ZOTAC ZONE, the left rear button works again without changing the right button’s binding.
* On Legion Go 2 with SteamOS, Panel de Control tries to reconnect the controller if it’s missing at startup.
* If HDR was enabled just for a game, quitting restores SDR even when the display responds slowly.
* If Steam offers adaptive brightness, you can turn it off next to the brightness slider to keep your manual level after a restart.
* Adjusting brightness as the screen wakes in Download Mode keeps the new level for that session.
* The selected Quick Access option stays in view as other cards load.
* Fixed a black screen when returning to Quick Access after enabling Duo. Customizing Home in Duo 0.9.0 no longer reloads it.
* If the floating Ambient mini player disappears, Steam regains controller input and playback continues.
* If you see two performance overlays, you can remove MangoHud for that game without losing other launch options.
* Game Bar now makes it clear that keyboard themes apply to Steam, not Windows.

#### Fans, power and battery

* You can drag fan curve points individually, even when they overlap.
* With an external AMD GPU connected, the monitor and fan curve use the handheld’s temperature when the GPUs can be told apart.
* On Steam Deck, SteamOS takes over if the fan stays idle for six seconds when it should be spinning.
* On the original Legion Go, the system takes over if the fan keeps racing while the device is cool.
* When you disable or uninstall Panel de Control, fan and power control return to the system first.
* With manual TDP on supported devices, Boost shows peak in-game power and the sustained limit at that moment.
* On OneXFly F1 Pro, Auto-TDP can use measured APU power if the power limits can’t be read at startup.
* On Snapdragon devices, you can clear a saved charge limit if the system stops recognizing it.
* Reports include more details on brightness, HDR, fans and Steam crashes, even after a restart.

### Italiano

#### Cinque nuovi giochi nella sezione degli upscaler

* Monster Hunter: World supporta FSR 4.1.2. Puoi riparare una vecchia installazione senza perdere le impostazioni.
* Digimon Story Time Stranger supporta FSR 4.1.2 e permette di regolare la qualità in partita.
* In Grand Theft Auto IV: The Complete Edition puoi usare FSR 4.1.2 con Vulkan.
* Warhammer 40,000: Rogue Trader supporta FSR 4.1.2 Lite.
* In DRAGON BALL: Sparking! ZERO puoi usare FSR 4 e la generazione dei fotogrammi.
* Per GTA IV e Sparking! ZERO, Panel de Control aggiunge e rimuove automaticamente le opzioni di avvio di Steam senza toccare le tue.

#### Quattro giochi riprovati durante una partita

* In Elden Ring sono stati provati FSR 4.1.2 Lite e la generazione dei fotogrammi ×2 offline.
* Dopo una reinstallazione di Red Dead Redemption 2, Panel de Control non attiva più FSR 2 con Vulkan. FSR 4.1.2 Lite è stato provato con Mako ×2.
* L’upscaling di Resident Evil 4 Remake è stato provato. Su Windows un avviso segnala eventuali file mancanti.
* Horizon Zero Dawn Complete Edition è stato provato con DittoSR 0.7.1 senza generazione dei fotogrammi.

#### Upscaler e libreria

* Su Decky puoi installare otto mod per prestazioni e upscaling direttamente dalla sezione degli upscaler.
* Dal menu del gioco su Steam puoi aprire gli upscaler e le opzioni di avvio anche se manca Gioca.
* Su SteamOS puoi scegliere il Proton provato con il gioco e tornare alla selezione automatica anche dopo un aggiornamento.
* DittoSR 0.7.1 è disponibile in OptiScaler. L’indicatore non lo confonde più con FSR.
* L’indicatore mostra l’upscaler in uso e non conserva più il modello della partita precedente.
* Sulle Radeon RX 9000 ha la precedenza FSR 4.1.2 FP8. Puoi scegliere anche INT8.
* Con Mako 5.5 su Linux puoi scegliere Vividezza, Chiarezza, Seppia o Bianco e nero per ogni gioco.
* Mako 5 può usare il profilo del gioco quando lo avvii da Heroic installato tramite Flatpak.
* Lossless Scaling ricorda le impostazioni di ogni gioco anche se torni a usare un altro strumento.
* Se l’importazione delle impostazioni di Lossless Scaling fallisce, vengono ripristinati i file originali.
* Le opzioni di avvio restano salvate anche se Steam non risponde.
* Su Linux è stato verificato il rilevamento delle AppImage. I giochi EA non installati di Unifideck non compaiono più come giochi nativi.
* Su Windows compaiono i giochi Xbox registrati e i collegamenti non Steam. Le opzioni di avvio lunghe non nascondono più altri giochi.
* Su Windows, Panel de Control verifica i file di DBSZ e non modifica le copie protette o indistinguibili.
* In Halo, il programma di avvio anti-cheat non viene più proposto come eseguibile per installare l’upscaler.

#### Controller, schermo e temi

* Su Steam Deck puoi assegnare screenshot o tasti a L4, L5, R4 e R5 per uno o tutti i giochi. Steam Input mantiene le sue assegnazioni.
* Le scorciatoie di Steam Deck funzionano anche se il controller tarda a comparire all’avvio.
* Su ZOTAC ZONE il pulsante posteriore sinistro funziona di nuovo senza cambiare la funzione del destro.
* Su Legion Go 2 con SteamOS, Panel de Control prova a ricollegare il controller se non compare all’avvio.
* Se hai attivato l’HDR solo per un gioco, all’uscita torni a SDR anche se lo schermo tarda a rispondere.
* Se Steam offre la luminosità adattiva, puoi disattivarla accanto al cursore della luminosità per mantenere il livello manuale dopo il riavvio.
* Se regoli la luminosità mentre lo schermo si riaccende in modalità download, il nuovo livello rimane per tutta la sessione.
* La voce selezionata nel menu rapido resta visibile mentre si caricano le altre schede.
* Risolto lo schermo nero al ritorno nel menu rapido dopo aver attivato Duo. Con Duo 0.9.0 la personalizzazione non ricarica più la schermata iniziale.
* Se il mini lettore mobile scompare, il controller torna a comandare Steam e la riproduzione continua.
* Se vedi due indicatori delle prestazioni, puoi togliere MangoHud solo da quel gioco senza perdere le altre opzioni di avvio.
* La Game Bar chiarisce che i temi cambiano la tastiera di Steam, non quella di Windows.

#### Ventole, consumi e batteria

* Puoi spostare i punti della curva della ventola uno alla volta, anche se si sovrappongono.
* Con una GPU AMD esterna, il monitor e la curva usano la temperatura del dispositivo portatile se le due GPU sono distinguibili.
* Su Steam Deck, SteamOS riprende il controllo se la ventola resta ferma per sei secondi quando dovrebbe girare.
* Sulla prima Legion Go, il sistema riprende il controllo se la ventola resta ad alti giri con la console fredda.
* Quando disattivi o disinstalli Panel de Control, il sistema riprende subito il controllo delle ventole e della potenza.
* Con TDP manuale sui dispositivi compatibili, Boost mostra il picco di consumo in gioco e il limite sostenuto in quel momento.
* Su OneXFly F1 Pro, Auto-TDP può usare il consumo misurato dell’APU se all’avvio non è possibile leggere i limiti di potenza.
* Sui dispositivi Snapdragon puoi cancellare il limite di carica salvato se il sistema non lo riconosce più.
* Le segnalazioni includono più dettagli su luminosità, HDR, ventole e arresti di Steam, anche dopo un riavvio.

### Deutsch

#### Fünf neue Spiele für Upscaler

* Monster Hunter: World unterstützt FSR 4.1.2. Bei einer Reparatur bleiben deine Einstellungen erhalten.
* Digimon Story Time Stranger unterstützt FSR 4.1.2. Die Qualität lässt sich im Spiel ändern.
* In Grand Theft Auto IV: The Complete Edition kannst du FSR 4.1.2 mit Vulkan nutzen.
* Warhammer 40,000: Rogue Trader unterstützt jetzt FSR 4.1.2 Lite.
* DRAGON BALL: Sparking! ZERO unterstützt FSR 4 und Frame-Generierung.
* Für GTA IV und Sparking! ZERO fügt Panel de Control die nötigen Steam-Startoptionen automatisch hinzu und entfernt sie wieder. Deine eigenen bleiben erhalten.

#### Vier Spiele erneut im Spielbetrieb getestet

* Elden Ring wurde offline mit FSR 4.1.2 Lite und zweifacher Frame-Generierung getestet.
* Nach einer Neuinstallation von Red Dead Redemption 2 aktiviert Panel de Control FSR 2 nicht mehr unter Vulkan. Getestet wurde FSR 4.1.2 Lite mit Mako ×2.
* Das Upscaling in Resident Evil 4 Remake wurde getestet. Unter Windows erscheint ein Hinweis, wenn Dateien fehlen.
* Horizon Zero Dawn Complete Edition wurde mit DittoSR 0.7.1 ohne Frame-Generierung getestet.

#### Upscaler und Bibliothek

* Unter Decky lassen sich acht Leistungs- und Upscaling-Mods direkt im Upscaler-Menü installieren.
* Das Steam-Spielmenü bietet Upscaler und Startoptionen auch dann an, wenn Spielen fehlt.
* Unter SteamOS kannst du die getestete Proton-Version wählen und auch nach einem Spielupdate zur Automatik zurückkehren.
* DittoSR 0.7.1 ist in OptiScaler verfügbar. Die Anzeige verwechselt es nicht mehr mit FSR.
* Die Anzeige zeigt den aktiven Upscaler und übernimmt nicht mehr das Modell der letzten Partie.
* Auf Radeon RX 9000 hat FSR 4.1.2 FP8 Vorrang. INT8 bleibt verfügbar.
* Mit Mako 5.5 unter Linux kannst du für jedes Spiel Lebendigkeit, Klarheit, Sepia oder Schwarzweiß wählen.
* Mako 5 kann dein Spielprofil auch beim Start über die Flatpak-Version von Heroic verwenden.
* Lossless Scaling behält deine Einstellungen pro Spiel, auch wenn du wieder ein anderes Tool nutzt.
* Scheitert der Import der Einstellungen für Lossless Scaling, werden die Originaldateien wiederhergestellt.
* Deine Startoptionen bleiben erhalten, auch wenn Steam nicht antwortet.
* Unter Linux wurde die AppImage-Erkennung geprüft. Nicht installierte EA-Spiele aus Unifideck erscheinen nicht mehr als native Spiele.
* Unter Windows erscheinen registrierte Xbox-Spiele und Steam-fremde Verknüpfungen. Lange Startoptionen blenden keine Spiele mehr aus.
* Unter Windows prüft Panel de Control die DBSZ-Dateien und überspringt geschützte oder nicht eindeutig erkennbare Kopien.
* In Halo wird der Anti-Cheat-Launcher nicht mehr als Ziel für die Upscaler-Installation angeboten.

#### Controller, Anzeige und Designs

* Auf dem Steam Deck kannst du L4, L5, R4 und R5 global oder pro Spiel mit Screenshots oder Tasten belegen. Die Steam-Input-Belegung bleibt erhalten.
* Steam-Deck-Kurzbefehle funktionieren auch bei später Controller-Erkennung zum Start.
* Auf der ZOTAC ZONE funktioniert die linke Rücktaste wieder. Die rechte behält ihre Belegung.
* Auf der Legion Go 2 mit SteamOS versucht Panel de Control, einen beim Start fehlenden Controller wieder zu verbinden.
* Ist HDR nur für ein Spiel aktiv, kehrt die Anzeige beim Beenden auch bei langsamer Reaktion zu SDR zurück.
* Bietet Steam adaptive Helligkeit an, kannst du sie neben dem Helligkeitsregler ausschalten, damit dein manueller Wert nach einem Neustart erhalten bleibt.
* Änderst du die Helligkeit beim Aufwachen des Bildschirms im Download-Modus, bleibt der neue Wert für diese Sitzung erhalten.
* Die Auswahl im Schnellmenü bleibt sichtbar, während weitere Karten laden.
* Nach der Aktivierung von Duo bleibt das Schnellmenü nicht mehr schwarz. Unter Duo 0.9.0 lädt die Startseite beim Anpassen nicht mehr neu.
* Verschwindet der schwebende Miniplayer, kannst du Steam wieder mit dem Controller steuern. Die Wiedergabe läuft weiter.
* Bei zwei Leistungsanzeigen kannst du MangoHud nur für dieses Spiel entfernen. Andere Startoptionen bleiben erhalten.
* Die Game Bar stellt klar, dass Tastaturdesigns für Steam gelten, nicht für Windows.

#### Lüfter, Leistung und Akku

* Die Punkte der Lüfterkurve lassen sich einzeln verschieben, auch wenn sie übereinanderliegen.
* Bei einer externen AMD-GPU nutzen Anzeige und Lüfterkurve die Temperatur des Handhelds, sofern beide GPUs unterscheidbar sind.
* Auf dem Steam Deck übernimmt SteamOS, wenn der Lüfter trotz Kühlbedarf sechs Sekunden stillsteht.
* Auf der ersten Legion Go übernimmt das System, wenn der Lüfter trotz kühlem Gerät weiter auf Hochtouren läuft.
* Beim Deaktivieren oder Deinstallieren von Panel de Control übernimmt das System zuerst die Lüfter- und Leistungssteuerung.
* Bei manueller TDP zeigt Boost auf unterstützten Geräten den Spitzenverbrauch im Spiel und das damalige Dauerleistungslimit.
* Auf dem OneXFly F1 Pro kann Auto-TDP die gemessene Leistungsaufnahme der APU nutzen, wenn die Leistungsgrenzen beim Start nicht lesbar sind.
* Auf Snapdragon-Geräten kannst du gespeicherte Ladelimits löschen, die das System nicht mehr erkennt.
* Fehlerberichte enthalten auch nach einem Neustart mehr Details zu Helligkeit, HDR, Lüftern und Steam-Abstürzen.

### Português (Brasil)

#### Cinco novos jogos com suporte a escalonamento

* Monster Hunter: World já aceita FSR 4.1.2. Você pode reparar uma instalação antiga sem perder os ajustes.
* Digimon Story Time Stranger já aceita FSR 4.1.2 e ajustes de qualidade durante a partida.
* Em Grand Theft Auto IV: The Complete Edition, você pode usar FSR 4.1.2 com Vulkan.
* Warhammer 40,000: Rogue Trader agora aceita FSR 4.1.2 Lite.
* Em DRAGON BALL: Sparking! ZERO, você pode usar FSR 4 e geração de quadros.
* Em GTA IV e Sparking! ZERO, o Panel de Control adiciona e remove automaticamente as opções de inicialização do Steam sem alterar as suas.

#### Quatro jogos testados novamente em partida

* Elden Ring foi testado offline com FSR 4.1.2 Lite e geração de quadros ×2.
* Após reinstalar Red Dead Redemption 2, o Panel de Control não ativa mais o FSR 2 com Vulkan. O FSR 4.1.2 Lite foi testado com Mako ×2.
* O escalonamento de Resident Evil 4 Remake foi testado. No Windows, um aviso indica se faltam arquivos.
* Horizon Zero Dawn Complete Edition foi testado com DittoSR 0.7.1, sem geração de quadros.

#### Escalonamento e biblioteca

* No Decky, oito mods de desempenho e escalonamento podem ser instalados direto na seção de escalonamento.
* O menu do jogo no Steam dá acesso ao escalonamento e às opções de inicialização mesmo sem o botão Jogar.
* No SteamOS, você pode escolher a versão do Proton testada com o jogo e voltar à seleção automática mesmo após uma atualização.
* O DittoSR 0.7.1 está disponível no OptiScaler. O indicador não o confunde mais com FSR.
* O indicador mostra o escalonador em uso e não exibe mais o modelo da partida anterior.
* Nas Radeon RX 9000, o FSR 4.1.2 FP8 tem prioridade. Você também pode escolher INT8.
* Com o Mako 5.5 no Linux, você pode escolher Vibrância, Clareza, Sépia ou Preto e branco por jogo.
* O Mako 5 pode usar o perfil do jogo ao iniciá-lo pelo Heroic instalado via Flatpak.
* O Lossless Scaling mantém os ajustes por jogo mesmo se você voltar a usar outra ferramenta.
* Se a importação dos ajustes do Lossless Scaling falhar, os arquivos originais serão restaurados.
* Suas opções de inicialização são mantidas mesmo se o Steam não responder.
* No Linux, a detecção de AppImage foi revisada. Jogos da EA não instalados do Unifideck não aparecem mais como nativos.
* No Windows aparecem jogos Xbox registrados e atalhos externos do Steam. Opções de inicialização longas não escondem mais outros jogos.
* No Windows, o Panel de Control verifica os arquivos do DBSZ e evita alterar cópias protegidas ou difíceis de distinguir.
* Em Halo, o inicializador antitrapaça não aparece mais como opção para instalar o escalonador.

#### Controles, tela e temas

* No Steam Deck, você pode atribuir capturas ou teclas a L4, L5, R4 e R5 por jogo ou para todos. O Steam Input mantém suas atribuições.
* Os atalhos do Steam Deck funcionam mesmo se o controle demorar a aparecer na inicialização.
* No ZOTAC ZONE, o botão traseiro esquerdo volta a funcionar sem mudar a função do direito.
* No Legion Go 2 com SteamOS, o Panel de Control tenta reconectar o controle se ele não aparecer na inicialização.
* Se você ativou o HDR só para um jogo, a tela volta ao SDR ao sair mesmo que demore a responder.
* Se o Steam oferecer brilho adaptativo, você pode desativá-lo ao lado do controle de brilho para manter o nível manual após reiniciar.
* Se você ajustar o brilho enquanto a tela acende no modo de download, o novo nível será mantido durante a sessão.
* A opção selecionada no menu rápido continua visível enquanto os outros cartões carregam.
* Corrigida a tela preta ao voltar ao menu rápido após ativar o Duo. No Duo 0.9.0, personalizar a tela inicial não a recarrega mais.
* Se o miniplayer flutuante desaparecer, o controle volta a funcionar no Steam e a reprodução continua.
* Se aparecerem dois indicadores de desempenho, você pode remover o MangoHud só desse jogo sem perder as outras opções.
* A Game Bar esclarece que os temas mudam o teclado do Steam, não o do Windows.

#### Ventoinhas, consumo e bateria

* Você pode mover os pontos da curva da ventoinha um por vez, mesmo quando estão sobrepostos.
* Com uma GPU AMD externa, o monitor e a curva usam a temperatura do portátil quando é possível distinguir as duas GPUs.
* No Steam Deck, o SteamOS assume o controle se a ventoinha ficar parada por seis segundos quando deveria girar.
* No Legion Go original, o sistema assume o controle se a ventoinha continuar acelerada com o aparelho frio.
* Ao desativar ou desinstalar o Panel de Control, o sistema retoma primeiro o controle das ventoinhas e da potência.
* Com TDP manual em aparelhos compatíveis, o Boost mostra o pico de consumo no jogo e o limite sustentado naquele momento.
* No OneXFly F1 Pro, o Auto-TDP pode usar o consumo medido da APU se não for possível ler os limites de potência na inicialização.
* Em aparelhos Snapdragon, você pode apagar o limite de carga salvo se o sistema deixar de reconhecê-lo.
* Os relatórios trazem mais detalhes sobre brilho, HDR, ventoinhas e falhas do Steam, mesmo após reiniciar.

### Français

#### Cinq nouveaux jeux compatibles avec la mise à l’échelle

* Monster Hunter: World prend en charge FSR 4.1.2. Vous pouvez réparer une ancienne installation sans perdre vos réglages.
* Digimon Story Time Stranger prend en charge FSR 4.1.2 et permet de régler la qualité en jeu.
* Grand Theft Auto IV: The Complete Edition prend en charge FSR 4.1.2 avec Vulkan.
* Warhammer 40,000: Rogue Trader prend désormais en charge FSR 4.1.2 Lite.
* DRAGON BALL: Sparking! ZERO prend en charge FSR 4 et la génération d’images.
* Pour GTA IV et Sparking! ZERO, Panel de Control ajoute et retire automatiquement les options de lancement Steam sans toucher aux vôtres.

#### Quatre jeux testés à nouveau en pleine partie

* Elden Ring a été testé hors ligne avec FSR 4.1.2 Lite et la génération d’images ×2.
* Après réinstallation de Red Dead Redemption 2, Panel de Control n’active plus FSR 2 avec Vulkan. FSR 4.1.2 Lite a été testé avec Mako ×2.
* La mise à l’échelle de Resident Evil 4 Remake a été testée. Sous Windows, un message signale les fichiers manquants.
* Horizon Zero Dawn Complete Edition a été testé avec DittoSR 0.7.1, sans génération d’images.

#### Mise à l’échelle et bibliothèque

* Sur Decky, huit mods de performance et de mise à l’échelle s’installent directement depuis la section de mise à l’échelle.
* Le menu du jeu dans Steam donne accès à la mise à l’échelle et aux options de lancement même sans le bouton Jouer.
* Sous SteamOS, vous pouvez choisir la version de Proton testée avec votre jeu et revenir au mode automatique même après une mise à jour.
* DittoSR 0.7.1 est disponible dans OptiScaler. L’indicateur ne le confond plus avec FSR.
* L’indicateur affiche la mise à l’échelle active et ne garde plus le modèle de la partie précédente.
* Sur les Radeon RX 9000, FSR 4.1.2 FP8 est prioritaire. Vous pouvez aussi choisir INT8.
* Avec Mako 5.5 sous Linux, vous pouvez choisir Éclat, Clarté, Sépia ou Noir et blanc pour chaque jeu.
* Mako 5 peut utiliser le profil du jeu quand vous le lancez depuis la version Flatpak de Heroic.
* Lossless Scaling conserve vos réglages par jeu même si vous repassez à un autre outil.
* Si l’importation des réglages de Lossless Scaling échoue, les fichiers d’origine sont restaurés.
* Vos options de lancement sont conservées même si Steam ne répond pas.
* La détection des AppImage a été vérifiée sous Linux. Les jeux EA non installés d’Unifideck n’apparaissent plus comme jeux natifs.
* Sous Windows, la liste inclut les jeux Xbox enregistrés et les raccourcis non-Steam. Les longues options de lancement ne masquent plus les autres jeux.
* Sous Windows, Panel de Control vérifie les fichiers de DBSZ et évite de modifier les copies protégées ou difficiles à distinguer.
* Dans Halo, le lanceur anti-triche n’est plus proposé pour installer l’outil de mise à l’échelle.

#### Manettes, affichage et thèmes

* Sur Steam Deck, vous pouvez attribuer des captures ou des touches à L4, L5, R4 et R5 pour un jeu ou pour tous. Steam Input garde ses affectations.
* Les raccourcis du Steam Deck fonctionnent même si la manette tarde à apparaître au démarrage.
* Sur ZOTAC ZONE, le bouton arrière gauche fonctionne à nouveau sans modifier l’affectation du droit.
* Sur Legion Go 2 sous SteamOS, Panel de Control tente de reconnecter la manette si elle manque au démarrage.
* Si le HDR est activé pour un seul jeu, l’écran repasse en SDR à la fermeture même s’il tarde à répondre.
* Si Steam propose la luminosité adaptative, vous pouvez la désactiver à côté du curseur de luminosité pour garder votre réglage manuel après un redémarrage.
* Si vous réglez la luminosité pendant que l’écran se rallume en mode téléchargement, le nouveau niveau est conservé pour la session.
* L’option sélectionnée dans le menu rapide reste visible pendant le chargement des autres cartes.
* L’écran noir au retour au menu rapide après activation de Duo a été corrigé. Avec Duo 0.9.0, personnaliser l’accueil ne le recharge plus.
* Si le mini-lecteur flottant disparaît, vous pouvez de nouveau contrôler Steam avec la manette et la lecture continue.
* Si deux indicateurs de performances apparaissent, vous pouvez retirer MangoHud pour ce jeu sans perdre les autres options de lancement.
* La Game Bar précise que les thèmes modifient le clavier de Steam et non celui de Windows.

#### Ventilateurs, consommation et batterie

* Vous pouvez déplacer les points de la courbe du ventilateur un par un, même s’ils se chevauchent.
* Avec un GPU AMD externe, le moniteur et la courbe utilisent la température de la console si les deux GPU sont identifiables.
* Sur Steam Deck, SteamOS reprend la main si le ventilateur reste arrêté six secondes alors qu’il devrait tourner.
* Sur la première Legion Go, le système reprend la main si le ventilateur reste à haut régime alors que la console est froide.
* Quand vous désactivez ou désinstallez Panel de Control, le système reprend d’abord le contrôle des ventilateurs et de la puissance.
* Avec le TDP manuel sur les appareils compatibles, Boost affiche le pic de consommation en jeu et la limite soutenue à cet instant.
* Sur OneXFly F1 Pro, Auto-TDP peut utiliser la consommation mesurée de l’APU si les limites de puissance sont illisibles au démarrage.
* Sur les appareils Snapdragon, vous pouvez effacer la limite de charge enregistrée si le système ne la reconnaît plus.
* Les rapports détaillent davantage la luminosité, le HDR, les ventilateurs et les plantages de Steam, même après un redémarrage.

## [0.110.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.109.2...panel-de-control-v0.110.0) (2026-12-15)


### Español

* En Decky puedes activar el mod de rendimiento de Eclipse en 15 juegos desde Escaladores, debajo de FSR. Puedes usarlo con o sin escalado y generación de frames.
* Descargar abre el archivo de Eclipse que corresponde a tu juego en Nexus Mods o Steam Deck Base. Panel de Control detecta la descarga y aplica el mod. Si ya lo tienes, usa Elegir archivo.
* Si el mod es para una versión anterior del juego, verás un aviso y podrás probarlo igualmente. Para instalarlo o quitarlo, cierra el juego primero.
* Antes de sustituir archivos, Panel de Control comprueba las copias de seguridad. Al quitar Eclipse recuperas los originales sin perder los cambios de las actualizaciones de Steam.
* En las versiones compatibles de Mafia: El Viejo Continente y Cronos: The New Dawn se instalan solo los paquetes de Eclipse para conservar el ejecutable de Steam.
* En Linux, Horizon Zero Dawn Complete Edition ya puede usar FSR 4 a través de la opción DLSS en equipos AMD compatibles con Proton. Panel de Control prepara los componentes necesarios sin sobrescribir otros mods que usen winmm.dll.
* En Horizon Forbidden West Complete Edition, Escaladores te indica que elijas AMD FSR 3 en el juego para usar FSR 4 con OptiScaler.
* En Linux, Añadir un mod acepta una DLL suelta. Si se interrumpe la importación, se conserva el mod anterior.
* El aviso de actualización se desplaza con el contenido del menú rápido y ya no tapa los controles. Si eliges Más tarde, no volverás a verlo hasta que haya otra versión.
* Al cerrar el aviso recuperas el control con el mando. También puedes volver a navegar si el tema oculta el botón Atrás de Decky.
* En Windows, Ajustes > Actualizaciones muestra la versión instalada y las novedades en tu idioma. Puedes buscar actualizaciones a mano o dejar que se comprueben a diario. Un punto en Ajustes te avisa cuando hay una disponible.
* Puedes actualizar desde Windows sin perder el aspecto elegido ni los ajustes de los escaladores. Panel de Control verifica la descarga, vuelve a abrirse al terminar y te indica si se completó la instalación.
* En el escritorio de Windows, la barra de título se adapta al tema y el contenido queda centrado al ensanchar o maximizar la ventana.

### English

* In Decky, you can enable the Eclipse performance mod for 15 games under FSR in Upscalers. It works independently of upscaling and frame generation.
* Download opens the Eclipse file for your game on Nexus Mods or Steam Deck Base. Panel de Control detects the download and applies the mod. If you already have it, use Choose file.
* If the mod was built for an older version of the game, you’ll see a warning but can still try it. Close the game before installing or removing the mod.
* Panel de Control checks backups before replacing files. Removing Eclipse restores the originals while keeping changes made by Steam updates.
* On supported versions of Mafia: The Old Country and Cronos: The New Dawn, only the Eclipse packs are installed, keeping the Steam executable intact.
* On Linux, Horizon Zero Dawn Complete Edition can now use FSR 4 through the DLSS option on supported AMD systems running Proton. Panel de Control sets up the required components without overwriting other mods that use winmm.dll.
* For Horizon Forbidden West Complete Edition, Upscalers tells you to select AMD FSR 3 in the game to use FSR 4 with OptiScaler.
* On Linux, Add a mod accepts a standalone DLL. If the import is interrupted, your previous mod stays in place.
* The update notice scrolls with the Quick Access menu instead of covering controls. Choose Later to hide it until the next version.
* Dismissing the notice returns focus to the controls. Controller navigation also works when a theme hides Decky’s Back button.
* On Windows, Settings > Updates shows the installed version and release notes in your language. Check manually or let the app check daily. A dot on Settings indicates an available update.
* Updating on Windows keeps your appearance and upscaler settings. Panel de Control verifies the download, reopens after installation and tells you whether the update completed.
* On the Windows desktop, the title bar matches your theme and the content stays centred when you widen or maximise the window.

### Italiano

* Nella sezione degli upscaler di Decky, sotto FSR, puoi attivare la mod di Eclipse per migliorare le prestazioni in 15 giochi. Puoi usarla indipendentemente dall’upscaling e dalla generazione dei fotogrammi.
* Il pulsante di download apre il file di Eclipse per il tuo gioco su Nexus Mods o Steam Deck Base. Panel de Control rileva il download e applica la mod. Se hai già il file, puoi selezionarlo manualmente.
* Se la mod è per una versione precedente del gioco, vedrai un avviso ma potrai comunque provarla. Chiudi il gioco prima di installarla o rimuoverla.
* Panel de Control verifica le copie di sicurezza prima di sostituire i file. Rimuovendo Eclipse ripristini gli originali senza perdere le modifiche degli aggiornamenti di Steam.
* Per le versioni compatibili di Mafia: Terra Madre e Cronos: The New Dawn vengono installati solo i pacchetti di Eclipse, mantenendo l’eseguibile di Steam.
* Su Linux, Horizon Zero Dawn Complete Edition può usare FSR 4 tramite l’opzione DLSS sui sistemi AMD compatibili con Proton. Panel de Control prepara i componenti necessari senza sovrascrivere altre mod che usano winmm.dll.
* Per Horizon Forbidden West Complete Edition, la sezione degli upscaler ti indica di scegliere AMD FSR 3 nel gioco per usare FSR 4 con OptiScaler.
* Su Linux puoi aggiungere una mod come singolo file DLL. Se l’importazione si interrompe, la mod precedente rimane al suo posto.
* L’avviso di aggiornamento scorre con il contenuto del menu rapido e non copre più i comandi. Se scegli Più tardi, non ricomparirà fino alla prossima versione.
* Quando chiudi l’avviso puoi riprendere la navigazione con il controller. Puoi farlo anche se il tema nasconde il pulsante Indietro di Decky.
* Su Windows, Impostazioni > Aggiornamenti mostra la versione installata e le novità nella tua lingua. Puoi cercare gli aggiornamenti a mano o attivare il controllo giornaliero. Un punto su Impostazioni segnala un aggiornamento disponibile.
* Su Windows gli aggiornamenti mantengono l’aspetto scelto e le impostazioni degli upscaler. Panel de Control verifica il download, si riapre dopo l’installazione e ti comunica l’esito.
* Sul desktop di Windows la barra del titolo segue il tema e il contenuto rimane centrato quando allarghi la finestra o la ingrandisci a tutto schermo.

### Deutsch

* In Decky kannst du im Bereich Upscaler unter FSR die Eclipse-Mod für 15 Spiele aktivieren. Sie funktioniert unabhängig von Upscaling und Frame-Generierung.
* Die Download-Schaltfläche öffnet die passende Eclipse-Datei auf Nexus Mods oder Steam Deck Base. Panel de Control erkennt den Download und installiert die Mod. Hast du die Datei schon, kannst du sie direkt auswählen.
* Ist die Mod für eine ältere Spielversion gedacht, erscheint ein Hinweis. Du kannst sie trotzdem ausprobieren. Schließe das Spiel vor der Installation oder dem Entfernen der Mod.
* Panel de Control prüft die Sicherungskopien, bevor es Dateien ersetzt. Beim Entfernen von Eclipse werden die Originale wiederhergestellt. Änderungen durch Steam-Updates bleiben erhalten.
* Bei unterstützten Versionen von Mafia: The Old Country und Cronos: The New Dawn werden nur die Eclipse-Pakete installiert. Die ausführbare Datei von Steam bleibt erhalten.
* Unter Linux kannst du in Horizon Zero Dawn Complete Edition auf unterstützten AMD-Systemen mit Proton über die DLSS-Option FSR 4 nutzen. Panel de Control richtet die nötigen Komponenten ein, ohne andere Mods zu überschreiben, die winmm.dll verwenden.
* Für Horizon Forbidden West Complete Edition zeigt dir der Bereich Upscaler, dass du im Spiel AMD FSR 3 auswählen musst, um FSR 4 mit OptiScaler zu nutzen.
* Unter Linux kannst du eine einzelne DLL als Mod hinzufügen. Wird der Import unterbrochen, bleibt die bisherige Mod erhalten.
* Der Update-Hinweis scrollt im Schnellzugriffsmenü mit und verdeckt keine Bedienelemente mehr. Wenn du Später wählst, erscheint der Hinweis erst bei der nächsten Version wieder.
* Nach dem Schließen des Hinweises kannst du mit dem Controller weiternavigieren. Das funktioniert auch, wenn ein Design die Zurück-Taste von Decky ausblendet.
* Unter Windows siehst du unter Einstellungen > Updates die installierte Version und die Neuerungen in deiner Sprache. Du kannst manuell oder täglich automatisch nach Updates suchen. Ein Punkt bei Einstellungen zeigt ein verfügbares Update an.
* Bei Windows-Updates der App bleiben dein Design und deine Upscaler-Einstellungen erhalten. Panel de Control prüft den Download, öffnet sich nach der Installation erneut und zeigt an, ob das Update erfolgreich war.
* Auf dem Windows-Desktop passt sich die Titelleiste dem Design an. Der Inhalt bleibt beim Verbreitern oder Maximieren des Fensters zentriert.

### Português (Brasil)

* Na seção de upscalers do Decky, abaixo do FSR, você pode ativar o mod de desempenho do Eclipse em 15 jogos. Ele funciona independentemente do upscaling e da geração de quadros.
* O botão de download abre o arquivo do Eclipse para o seu jogo no Nexus Mods ou no Steam Deck Base. O Panel de Control detecta o download e aplica o mod. Se já tiver o arquivo, você pode selecioná-lo manualmente.
* Se o mod for para uma versão anterior do jogo, você verá um aviso e ainda poderá testá-lo. Feche o jogo antes de instalar ou remover o mod.
* O Panel de Control verifica as cópias de segurança antes de substituir os arquivos. Ao remover o Eclipse, os originais são restaurados sem perder as alterações das atualizações do Steam.
* Nas versões compatíveis de Mafia: The Old Country e Cronos: The New Dawn, só os pacotes do Eclipse são instalados. O executável do Steam é mantido.
* No Linux, Horizon Zero Dawn Complete Edition permite usar o FSR 4 pela opção DLSS em sistemas AMD compatíveis com Proton. O Panel de Control prepara os componentes necessários sem sobrescrever outros mods que usam winmm.dll.
* Para Horizon Forbidden West Complete Edition, a seção de upscalers indica que você deve selecionar AMD FSR 3 no jogo para usar o FSR 4 com o OptiScaler.
* No Linux, você pode adicionar um mod como um único arquivo DLL. Se a importação for interrompida, o mod anterior será mantido.
* O aviso de atualização acompanha a rolagem do menu rápido e não cobre mais os controles. Se você escolher Mais tarde, o aviso só voltará na próxima versão.
* Ao fechar o aviso, você pode continuar navegando com o controle. A navegação também funciona quando o tema oculta o botão Voltar do Decky.
* No Windows, Configurações > Atualizações mostra a versão instalada e as novidades no seu idioma. Você pode buscar atualizações manualmente ou ativar a verificação diária. Um ponto em Configurações indica que há uma atualização disponível.
* No Windows, as atualizações mantêm a aparência escolhida e as configurações dos upscalers. O Panel de Control verifica o download, abre novamente após a instalação e informa se a atualização foi concluída.
* Na área de trabalho do Windows, a barra de título acompanha o tema e o conteúdo fica centralizado ao alargar ou maximizar a janela.

### Français

* Dans la section des upscalers de Decky, sous FSR, vous pouvez activer le mod de performance Eclipse pour 15 jeux. Il fonctionne indépendamment de la mise à l’échelle et de la génération d’images.
* Le bouton de téléchargement ouvre le fichier Eclipse de votre jeu sur Nexus Mods ou Steam Deck Base. Panel de Control détecte le téléchargement et applique le mod. Si vous avez déjà le fichier, vous pouvez le sélectionner manuellement.
* Si le mod est prévu pour une ancienne version du jeu, un avertissement s’affiche mais vous pouvez quand même l’essayer. Fermez le jeu avant d’installer ou de retirer le mod.
* Panel de Control vérifie les sauvegardes avant de remplacer les fichiers. Retirer Eclipse restaure les originaux sans annuler les modifications des mises à jour de Steam.
* Pour les versions compatibles de Mafia: The Old Country et de Cronos: The New Dawn, seuls les packs Eclipse sont installés afin de conserver l’exécutable de Steam.
* Sous Linux, Horizon Zero Dawn Complete Edition permet d’utiliser FSR 4 via l’option DLSS sur les systèmes AMD compatibles avec Proton. Panel de Control prépare les composants nécessaires sans écraser les autres mods qui utilisent winmm.dll.
* Pour Horizon Forbidden West Complete Edition, la section des upscalers indique de choisir AMD FSR 3 dans le jeu pour utiliser FSR 4 avec OptiScaler.
* Sous Linux, vous pouvez ajouter un mod sous forme de fichier DLL seul. Si l’importation est interrompue, le mod précédent est conservé.
* L’avis de mise à jour défile avec le contenu du menu rapide et ne masque plus les commandes. Si vous choisissez Plus tard, il ne réapparaîtra qu’à la prochaine version.
* Après avoir fermé l’avis, vous pouvez reprendre la navigation à la manette. Elle fonctionne aussi quand le thème masque le bouton Retour de Decky.
* Sous Windows, Paramètres > Mises à jour affiche la version installée et les nouveautés dans votre langue. Vous pouvez lancer la recherche manuellement ou activer la vérification quotidienne. Un point sur Paramètres signale une mise à jour disponible.
* Sous Windows, les mises à jour conservent le thème et les réglages des upscalers. Panel de Control vérifie le téléchargement, se rouvre après l’installation et indique si la mise à jour a abouti.
* Sur le bureau Windows, la barre de titre s’adapte au thème et le contenu reste centré quand vous élargissez ou maximisez la fenêtre.

## [0.109.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.109.1...panel-de-control-v0.109.2) (2026-12-14)


### Español

* Duo ya no desaparece de Inicio si CSS Loader deja de responder un instante.
* Si Steam no consigue abrir el editor de carátulas, puedes volver a intentarlo sin salir de Duo.
* Si las carátulas de Cromo cambian sin deslizarse o los menús de Duo no se animan, abre el escudo de Temas para comprobar si Steam detecta movimiento reducido.
* El HUD v2 se oculta cuando Steam te pregunta si quieres salir del juego y vuelve a aparecer si cancelas.
* Si Cromo devuelve el control a Steam por un fallo gráfico, Ambiente puede volver a reproducir la música y los tráileres del juego que selecciones en Inicio.
* Los informes de Temas indican si Cromo está visible y cuántas veces ha intentado recuperarse de un fallo gráfico.

### English

* Duo no longer disappears from Home if CSS Loader briefly stops responding.
* If Steam fails to open the cover editor, you can try again without leaving Duo.
* If Cromo’s covers change without sliding or Duo’s menus don’t animate, open the shield in Themes to check whether Steam reports reduced motion.
* HUD v2 hides when Steam asks if you want to exit a game and comes back if you cancel.
* If Cromo returns control to Steam after a graphics error, Ambient can resume playing music and trailers for the game you select on Steam’s Home screen.
* Theme reports now show whether Cromo was visible on screen and how many times it tried to recover from a graphics error.

### Italiano

* Duo non scompare più dalla schermata iniziale se CSS Loader smette di rispondere per un attimo.
* Se Steam non riesce ad aprire l’editor delle copertine, puoi riprovare senza uscire da Duo.
* Se le copertine di Cromo cambiano senza scorrere o i menu di Duo non si animano, apri lo scudo nella sezione Temi per verificare se Steam segnala che la riduzione del movimento è attiva.
* L’HUD v2 si nasconde quando Steam ti chiede se vuoi uscire dal gioco e ricompare se annulli.
* Se Cromo restituisce il controllo a Steam per un errore grafico, Ambiente può tornare a riprodurre la musica e i trailer del gioco che selezioni nella schermata iniziale di Steam.
* I rapporti sui temi indicano se Cromo era visibile sullo schermo e quanti tentativi ha fatto per riprendersi da un errore grafico.

### Deutsch

* Duo verschwindet nicht mehr vom Startbildschirm, wenn CSS Loader kurz nicht reagiert.
* Wenn Steam den Cover-Editor nicht öffnen kann, kannst du es erneut versuchen, ohne Duo zu verlassen.
* Wenn die Cover in Cromo ohne Übergang wechseln oder die Menüs in Duo nicht animiert sind, kannst du unter Themes über das Schildsymbol prüfen, ob Steam eine reduzierte Bewegung meldet.
* Das HUD v2 wird ausgeblendet, wenn Steam dich fragt, ob du das Spiel beenden möchtest. Brichst du ab, erscheint es wieder.
* Wenn Cromo nach einem Grafikfehler die Steuerung an Steam zurückgibt, kann Ambiente wieder Musik und Trailer zum ausgewählten Spiel auf dem Steam-Startbildschirm abspielen.
* Die Theme-Berichte zeigen, ob Cromo auf dem Bildschirm sichtbar war und wie oft es nach einem Grafikfehler versucht hat, die Anzeige wiederherzustellen.

### Português (Brasil)

* O Duo não desaparece mais da tela inicial quando o CSS Loader para de responder por um instante.
* Se o Steam não conseguir abrir o editor de capas, você pode tentar de novo sem sair do Duo.
* Se as capas do Cromo mudarem sem deslizar ou os menus do Duo ficarem sem animação, abra o escudo em Temas para verificar se o Steam indica que a redução de movimento está ativa.
* O HUD v2 fica oculto quando o Steam pergunta se você quer sair do jogo e reaparece se você cancelar.
* Se o Cromo devolver o controle ao Steam após uma falha gráfica, o Ambiente pode voltar a reproduzir as músicas e os trailers do jogo que você selecionar na tela inicial do Steam.
* Os relatórios de Temas mostram se o Cromo apareceu na tela e quantas vezes tentou se recuperar de uma falha gráfica.

### Français

* Duo ne disparaît plus de l’accueil si CSS Loader cesse de répondre un instant.
* Si Steam ne parvient pas à ouvrir l’éditeur de jaquettes, vous pouvez réessayer sans quitter Duo.
* Si les jaquettes de Cromo changent sans défiler ou si les menus de Duo ne s’animent pas, ouvrez le bouclier dans Thèmes pour vérifier si Steam signale que la réduction des mouvements est activée.
* Le HUD v2 se masque quand Steam vous demande si vous voulez quitter le jeu et réapparaît si vous annulez.
* Si Cromo rend la main à Steam après un problème graphique, Ambiance peut à nouveau lire la musique et les bandes-annonces du jeu sélectionné sur l’écran d’accueil de Steam.
* Les rapports de la section Thèmes indiquent si Cromo était visible à l’écran et combien de tentatives de récupération ont suivi un problème graphique.

## [0.109.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.109.0...panel-de-control-v0.109.1) (2026-12-13)


### Español

* Si al instalar Cromo te salía el error artifact_too_large, ya puedes volver a probar. Si el archivo de un tema llega vacío, Panel de Control lo vuelve a descargar automáticamente.
* Temas podía avisarte de que no tenías conexión a Internet cuando el servidor no indicaba cuánto ocupaba el catálogo. Ahora se carga igualmente.

### English

* If you got the artifact_too_large error when installing Cromo, give it another try. If a theme download comes back empty, Panel de Control now tries again automatically.
* Themes could say you were offline even when everything else worked. The catalog now loads even if the server leaves out the file size.

### Italiano

* Se ti compariva l’errore artifact_too_large quando provavi a installare Cromo, ora puoi riprovare. Se il file di un tema arriva vuoto, Panel de Control lo scarica di nuovo in automatico.
* Nella sezione Temi poteva comparire un avviso di connessione assente anche se Internet funzionava. Ora il catalogo si carica anche quando il server non indica le dimensioni del file.

### Deutsch

* Wenn bei der Installation von Cromo der Fehler artifact_too_large aufgetreten ist, versuch es noch einmal. Liefert der Server für ein Theme eine leere Datei, startet Panel de Control den Download automatisch neu.
* Unter Themes konnte die Meldung erscheinen, dass du offline bist, obwohl deine Internetverbindung funktionierte. Der Katalog lädt jetzt auch dann, wenn der Server keine Dateigröße angibt.

### Português (Brasil)

* Se apareceu o erro artifact_too_large ao instalar o Cromo, pode tentar de novo. Se o arquivo de um tema vier vazio, o Panel de Control repete o download automaticamente.
* A seção Temas podia avisar que você estava sem internet mesmo com a conexão funcionando. Agora o catálogo carrega mesmo quando o servidor não informa o tamanho do arquivo.

### Français

* Si l’erreur artifact_too_large s’affichait à l’installation de Cromo, vous pouvez réessayer. Si le fichier d’un thème arrive vide, Panel de Control relance automatiquement le téléchargement.
* La section Thèmes pouvait indiquer que vous étiez hors ligne alors que votre connexion fonctionnait. Le catalogue se charge désormais même si le serveur ne précise pas la taille du fichier.

## [0.109.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.108.0...panel-de-control-v0.109.0) (2026-12-13)


### Español

* Cuando Cromo llegue al catálogo, su ficha mostrará el carrusel de Inicio y sus atajos. A sirve para jugar o instalar y X para ver los detalles del juego.
* En Windows con Cromo, pulsa Xbox una vez para abrir Game Bar. Dos pulsaciones seguidas abren el menú de Steam en Big Picture o el menú de pausa durante una partida.
* Puedes mostrar u ocultar el HUD v2 con el mismo atajo de mando o teclado en todos los juegos. Si lo ocultas durante una partida, volverá a aparecer en la siguiente.
* El HUD v2 puede mostrar los FPS junto a la temperatura de la CPU, la GPU o la batería si hay un sensor compatible. Si falta una lectura, el HUD vuelve a intentarlo y ya no muestra un porcentaje de uso en su lugar.
* En Fondo de prueba, las opciones Automático, Escena oscura y Escena clara aparecen en la primera fila, con una vista previa de cada una.
* Al abrir el menú de acceso rápido, las pestañas aparecen desde el principio en el orden que guardaste. Si cambias rápido de pestaña, la de Decky ya no se queda en blanco.
* Los botones y las tarjetas de Panel de Control se adaptan al tema activo. Al mover el foco con el mando, el contorno sigue la forma de cada botón.
* El tema y las indicaciones de los botones ya no desaparecen al configurar el mando en Steam Input.
* Con Ambiente activo, hay menos tirones al pasar de una pantalla de Steam a otra.
* Los informes de diagnóstico conservan la última lectura de la batería tras un apagado inesperado y registran cuánto duró la suspensión y si hubo fallos.

### English

* Once Cromo is available in the catalog, its preview will show the Home carousel and shortcuts. Press A to play or install and X for game details.
* On Windows with Cromo active, press Xbox once for Game Bar. A double press opens the Steam menu in Big Picture or the pause menu during a game.
* Use the same controller or keyboard shortcut to show or hide HUD v2 in any game. If you hide it during a session, it returns the next time you play.
* HUD v2 can show FPS alongside CPU, GPU or battery temperature on devices with a compatible sensor. If a reading is missing, the HUD checks again and no longer shows a usage percentage in its place.
* The first row of Test background now shows previews for Automatic, Dark scene and Bright scene.
* Quick Access loads your saved tab layout as soon as it opens. The Decky tab no longer goes blank when you switch tabs quickly.
* Buttons and cards in Panel de Control follow the active theme. As you navigate with a controller, the focus ring follows each button’s shape.
* The theme and button prompts stay visible while you configure your controller in Steam Input.
* Switching between Steam screens is smoother with Ambient enabled.
* Diagnostic reports retain the last battery reading after an unexpected shutdown and record sleep duration and failed attempts to enter sleep.

### Italiano

* Quando Cromo arriverà nel catalogo, la sua scheda mostrerà il carosello della schermata iniziale e le scorciatoie. Premi A per giocare o installare e X per i dettagli del gioco.
* Su Windows con Cromo attivo, premi Xbox una volta per aprire Game Bar. Due pressioni consecutive aprono il menu di Steam in Big Picture o il menu di pausa durante una partita.
* Puoi usare la stessa scorciatoia da controller o tastiera per mostrare o nascondere l’HUD v2 in tutti i giochi. Se lo nascondi durante una partita, ricompare alla successiva.
* L’HUD v2 può mostrare gli FPS accanto alla temperatura della CPU, della GPU o della batteria se il dispositivo ha un sensore compatibile. Se manca una lettura, l’HUD riprova e non mostra più una percentuale di utilizzo al suo posto.
* Nella prima riga di Sfondo di prova trovi le anteprime di Automatico, Scena scura e Scena chiara.
* Il menu di accesso rapido carica subito la disposizione salvata delle schede. Risolto anche un problema che poteva lasciare vuota la scheda di Decky passando rapidamente da una scheda all’altra.
* I pulsanti e le schede di Panel de Control si adattano al tema attivo. Quando usi il controller, il contorno di selezione segue la forma di ogni pulsante.
* Il tema e le indicazioni dei pulsanti restano visibili mentre configuri il controller in Steam Input.
* Con Atmosfera attiva, il passaggio da una schermata di Steam all’altra è più fluido.
* I rapporti di diagnostica conservano l’ultima lettura della batteria dopo uno spegnimento imprevisto e registrano la durata della sospensione e gli eventuali tentativi di sospensione non riusciti.

### Deutsch

* Sobald Cromo im Katalog verfügbar ist, zeigt die Vorschau das Spielekarussell der Startseite. Mit A kannst du ein Spiel starten oder installieren, mit X die Spieldetails aufrufen.
* Unter Windows öffnet ein Druck auf die Xbox-Taste bei aktivem Cromo die Game Bar. Drückst du zweimal kurz hintereinander, öffnet sich in Big Picture das Steam-Menü und im Spiel das Pausenmenü.
* Mit derselben Tastenkombination auf dem Controller oder der Tastatur kannst du das HUD v2 in allen Spielen ein- und ausblenden. Blendest du es aus, erscheint es beim nächsten Spielstart wieder.
* Bei passenden Sensoren kann das HUD v2 neben den FPS die CPU-, GPU- oder Akkutemperatur anzeigen. Fehlt ein Messwert, fragt das HUD ihn erneut ab und zeigt an seiner Stelle keinen Auslastungswert mehr an.
* Unter Testhintergrund siehst du in der ersten Reihe eine Vorschau für Automatisch, Dunkle Szene und Helle Szene.
* Der Schnellzugriff lädt die gespeicherte Anordnung der Tabs direkt beim Öffnen. Der Decky-Tab bleibt beim schnellen Wechseln zwischen Tabs nicht mehr leer.
* Schaltflächen und Karten in Panel de Control passen sich dem aktiven Design an. Beim Navigieren mit dem Controller folgt die Markierung der Form der jeweiligen Schaltfläche.
* Wenn du deinen Controller in Steam Input konfigurierst, bleiben das Design und die Tastenhinweise sichtbar.
* Mit aktiviertem Ambiente läuft der Wechsel zwischen Steam-Seiten flüssiger.
* Diagnoseberichte enthalten auch nach einem unerwarteten Ausschalten den letzten Akkumesswert. Sie zeigen außerdem, wie lange das Gerät im Standby war und ob der Wechsel in den Standby fehlgeschlagen ist.

### Português (Brasil)

* Quando o Cromo chegar ao catálogo, a prévia vai mostrar o carrossel da tela inicial e seus atalhos. Pressione A para jogar ou instalar e X para ver os detalhes do jogo.
* No Windows, com o Cromo ativo, pressione o botão Xbox uma vez para abrir a Game Bar. Dois toques seguidos abrem o menu do Steam no Big Picture ou o menu de pausa durante uma partida.
* Use o mesmo atalho no controle ou no teclado para mostrar ou ocultar o HUD v2 em todos os jogos. Se você ocultar o HUD durante uma partida, ele volta a aparecer na próxima.
* Com um sensor compatível, o HUD v2 pode exibir os FPS ao lado da temperatura da CPU, da GPU ou da bateria. Se faltar uma leitura, o HUD tenta de novo e não exibe mais um percentual de uso no lugar da temperatura.
* Em Fundo de teste, a primeira linha mostra as prévias de Automático, Cena escura e Cena clara.
* O menu de acesso rápido carrega a disposição salva das abas assim que você o abre. A aba do Decky não fica mais em branco quando você alterna rapidamente entre as abas.
* Os botões e cartões do Panel de Control se adaptam ao tema ativo. Ao navegar com o controle, o contorno de seleção acompanha o formato de cada botão.
* O tema e as indicações dos botões continuam visíveis enquanto você configura o controle no Steam Input.
* Com o Ambiente ativo, a troca de telas no Steam ficou mais fluida.
* Os relatórios de diagnóstico mantêm a última leitura da bateria após um desligamento inesperado e registram a duração da suspensão e as falhas ao entrar nesse modo.

### Français

* Quand Cromo sera disponible dans le catalogue, sa fiche présentera le carrousel de l’accueil et ses raccourcis. Appuyez sur A pour jouer ou installer un jeu et sur X pour consulter ses détails.
* Sous Windows, avec Cromo, appuyez une fois sur la touche Xbox pour ouvrir la Game Bar. Un double appui ouvre le menu Steam dans Big Picture ou le menu de pause en pleine partie.
* Un même raccourci à la manette ou au clavier permet d’afficher ou de masquer le HUD v2 dans tous vos jeux. Si vous le masquez pendant une partie, il réapparaît à la suivante.
* Avec un capteur compatible, le HUD v2 peut afficher les FPS à côté de la température du processeur, du GPU ou de la batterie. Si une valeur manque, le HUD interroge à nouveau le capteur et n’affiche plus de pourcentage d’utilisation à sa place.
* La première ligne d’Arrière-plan de test affiche un aperçu des options Automatique, Scène sombre et Scène claire.
* Le menu d’accès rapide reprend la disposition enregistrée des onglets dès son ouverture. L’onglet Decky ne reste plus vide quand vous passez rapidement d’un onglet à l’autre.
* Les boutons et les cartes de Panel de Control s’adaptent au thème actif. Quand vous naviguez à la manette, le contour de sélection épouse la forme de chaque bouton.
* Le thème et les indications des touches restent visibles pendant la configuration de la manette dans Steam Input.
* Avec Ambiance, le passage d’un écran Steam à l’autre est plus fluide.
* Les rapports de diagnostic conservent le dernier relevé de la batterie après un arrêt inattendu et indiquent la durée de la veille ainsi que les éventuels échecs de mise en veille.

## [0.108.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.107.1...panel-de-control-v0.108.0) (2026-12-11)


### Español

El HUD v2 estrena dos plantillas y nuevas piezas que puedes combinar en el editor para crear tu propio diseño.

* Con la plantilla Autonomía del HUD v2 puedes ver de un vistazo cuánta batería te queda, para cuánto tiempo de juego da y cuántos vatios estás gastando. Al enchufar el cargador, el estado de carga ocupa el lugar del tiempo restante.
* La plantilla Sesión reúne la hora, cuánto llevas jugando esta vez y el tiempo total que Steam registra para ese juego.
* Si estás ajustando un juego para que dure más la batería, puedes añadir FPS/W desde el editor. Mientras juegas con batería, te muestra cuántos fotogramas por segundo consigues por cada vatio.
* También puedes elegir un objetivo de 30, 40 o 60 FPS y ver el margen del último fotograma en milisegundos. Si el valor es negativo, ese fotograma ha tardado más de lo que permite tu objetivo.

### English

HUD v2 adds two templates and new pieces you can combine in the editor to build your own layout.

* The Battery life template in HUD v2 shows your charge, estimated playtime left and power draw at a glance. Plug in the charger and the remaining time gives way to the charging status.
* The Session template shows the clock, how long you've been playing this session and your total Steam playtime for that game.
* When tuning a game for longer battery life, add FPS/W in the editor to see how many frames per second you get for each watt drawn from the battery.
* Pick a target of 30, 40 or 60 FPS to see how much time the last frame had to spare, in milliseconds. A negative value means the frame took longer than your target allows.

### Italiano

Nell’HUD v2 trovi due nuovi modelli e nuovi elementi da combinare nell’editor per creare il tuo layout.

* Il modello Autonomia dell'HUD v2 mostra a colpo d'occhio la carica, il tempo di gioco rimasto e il consumo in watt. Quando colleghi il caricatore, al posto del tempo rimasto compare lo stato di carica.
* Il modello Sessione riunisce l'ora, il tempo trascorso nella partita in corso e il tempo totale registrato da Steam per quel gioco.
* Se stai regolando un gioco per far durare di più la batteria, puoi aggiungere FPS/W dall'editor. Quando giochi a batteria, vedi quanti fotogrammi al secondo ottieni per ogni watt consumato.
* Puoi scegliere un obiettivo di 30, 40 o 60 FPS e vedere il margine dell'ultimo fotogramma in millisecondi. Un valore negativo indica che quel fotogramma ha richiesto più tempo del previsto.

### Deutsch

Das HUD v2 hat zwei neue Vorlagen und neue Elemente, die du im Editor zu deinem eigenen Layout kombinieren kannst.

* Die Vorlage Akkulaufzeit im HUD v2 zeigt dir auf einen Blick den Ladestand, die geschätzte restliche Spielzeit und den Verbrauch in Watt. Schließt du das Ladegerät an, siehst du statt der Restzeit den Ladestatus.
* Die Vorlage Sitzung zeigt die Uhrzeit, die Dauer deiner aktuellen Partie und die gesamte Spielzeit, die Steam für dieses Spiel erfasst hat.
* Wenn du ein Spiel auf längere Akkulaufzeit abstimmst, kannst du im Editor FPS/W hinzufügen. Im Akkubetrieb siehst du dann, wie viele Bilder pro Sekunde du pro Watt bekommst.
* Für ein Ziel von 30, 40 oder 60 FPS kannst du dir anzeigen lassen, wie viele Millisekunden beim letzten Bild übrig waren. Ein negativer Wert bedeutet, dass das Bild länger gebraucht hat, als dein Ziel erlaubt.

### Português (Brasil)

O HUD v2 ganhou dois modelos e novas peças que você pode combinar no editor para montar seu próprio layout.

* O modelo Autonomia do HUD v2 mostra a carga da bateria, quanto tempo de jogo ainda resta e o consumo em watts. Ao conectar o carregador, o estado da carga aparece no lugar do tempo restante.
* O modelo Sessão mostra a hora, há quanto tempo você está jogando nesta sessão e o tempo total que a Steam registrou nesse jogo.
* Se estiver ajustando um jogo para a bateria durar mais, adicione FPS/W pelo editor. Ao jogar na bateria, você vê quantos quadros por segundo consegue por watt consumido.
* Escolha uma meta de 30, 40 ou 60 FPS para ver a margem do último quadro em milissegundos. Se o valor for negativo, aquele quadro demorou mais do que a meta permite.

### Français

Le HUD v2 propose deux nouveaux modèles et de nouveaux éléments à combiner dans l’éditeur pour créer votre propre affichage.

* Le modèle Autonomie du HUD v2 affiche le niveau de la batterie, le temps de jeu restant estimé et la consommation en watts. Quand vous branchez le chargeur, l'état de charge remplace le temps restant.
* Le modèle Session affiche l'heure, la durée de la partie en cours et le temps de jeu total enregistré par Steam pour ce jeu.
* Pour régler un jeu de façon à économiser la batterie, ajoutez FPS/W dans l'éditeur. Sur batterie, vous verrez combien d'images par seconde vous obtenez pour chaque watt consommé.
* Choisissez une cible de 30, 40 ou 60 FPS pour voir la marge de la dernière image en millisecondes. Une valeur négative signifie que l'image a pris plus de temps que ne le permet votre cible.

## [0.107.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.107.0...panel-de-control-v0.107.1) (2026-12-11)


### Español

* El HUD v2 ya se ve sobre los juegos con la versión beta (Preview) de Steam. Antes no aparecía y su interruptor salía desactivado.
* En Bazzite, el HUD de siempre ya no desaparece al salir de un juego.
* Red Dead Redemption 2 activa también el FSR 2 del propio juego al poner el escalador, porque sin él no había nada que escalar. Si ya lo tenías instalado, se aplica la próxima vez que abras el juego.
* En The Witcher 3 con gráfica AMD, la escena ya no se queda en negro: el juego se queda en AMD FSR y la generación de frames la hace Mako. Al quitarlo vuelven tus ajustes del juego tal como estaban.
* En Darktide, el escalador se instala junto al juego y no junto al compilador de shaders. Reparar arregla las instalaciones que ya tenías.
* Los accesos directos que no son de Steam aparecen en Escaladores en un segundo, aunque tengas bibliotecas con cientos de ellos.
* Si borras a mano las opciones de lanzamiento que pone Panel de Control para Mako, vuelven al guardar la generación de frames, sin tocar las tuyas.
* Escaladores avisa cuando una biblioteca de Steam está en una tarjeta SD o un disco sin montar, en vez de dejar sus juegos fuera sin explicación.
* Al pulsar Reiniciar Decky tras una actualización, el botón cambia al momento a Reiniciando Decky. Si el reinicio no llega a hacerse, puedes volver a pulsarlo.
* El fondo de Ambient ya no mezcla las imágenes de dos juegos a la vez cuando rota imágenes de tu biblioteca.
* Si el tráiler de un juego no se puede reproducir, Inicio vuelve a su fondo de siempre en lugar de quedarse en negro.

### English

* HUD v2 now shows over games on the Steam beta (Preview). Before, it never appeared and its switch was disabled.
* On Bazzite, the classic HUD no longer disappears after you leave a game.
* Red Dead Redemption 2 also turns on the game's own FSR 2 when you set up the upscaler, since without it there was nothing to upscale. If you already had it installed, it is applied the next time you open the game.
* In The Witcher 3 with an AMD graphics card, the scene no longer goes black: the game stays on AMD FSR and Mako handles frame generation. Removing it puts your game settings back exactly as they were.
* In Darktide, the upscaler is installed next to the game instead of next to the shader compiler. Repair fixes installs you already had.
* Non-Steam shortcuts show up in Upscalers within a second, even with libraries holding hundreds of them.
* If you delete by hand the launch options Panel de Control sets for Mako, they come back when you save frame generation, without touching your own.
* Upscalers tells you when a Steam library is on an SD card or drive that is not mounted, instead of leaving its games out with no explanation.
* When you press Restart Decky after an update, the button changes to Restarting Decky right away. If the restart does not happen, you can press it again.
* The Ambient background no longer blends pictures of two games at once when it rotates images from your library.
* If a game's trailer cannot play, Home goes back to its usual background instead of staying black.

### Italiano

* L'HUD v2 ora si vede sopra i giochi con la versione beta (Preview) di Steam. Prima non compariva e il suo interruttore era disattivato.
* Su Bazzite, l'HUD di sempre non sparisce più quando esci da un gioco.
* Red Dead Redemption 2 attiva anche l'FSR 2 del gioco quando imposti lo scaler, perché senza non c'era niente da scalare. Se lo avevi già installato, si applica la prossima volta che apri il gioco.
* In The Witcher 3 con scheda grafica AMD, la scena non diventa più nera: il gioco resta su AMD FSR e la generazione di frame la fa Mako. Togliendolo tornano le impostazioni del gioco esattamente com'erano.
* In Darktide, lo scaler si installa accanto al gioco e non accanto al compilatore degli shader. Ripara sistema le installazioni che avevi già.
* Le scorciatoie non di Steam compaiono in Upscaler in un secondo, anche con librerie che ne contengono centinaia.
* Se cancelli a mano le opzioni di avvio che Panel de Control imposta per Mako, tornano quando salvi la generazione di frame, senza toccare le tue.
* Upscaler ti avvisa quando una libreria di Steam è su una scheda SD o un disco non montato, invece di lasciare fuori i suoi giochi senza spiegazione.
* Quando premi Riavvia Decky dopo un aggiornamento, il pulsante passa subito a Riavvio di Decky. Se il riavvio non avviene, puoi premerlo di nuovo.
* Lo sfondo di Ambient non mescola più le immagini di due giochi insieme quando ruota le immagini della tua libreria.
* Se il trailer di un gioco non si può riprodurre, la Home torna al suo sfondo di sempre invece di restare nera.

### Deutsch

* Das HUD v2 erscheint jetzt auch mit der Beta-Version (Preview) von Steam über Spielen. Vorher tauchte es nie auf und sein Schalter war deaktiviert.
* Unter Bazzite verschwindet das gewohnte HUD nicht mehr, wenn du ein Spiel verlässt.
* Red Dead Redemption 2 schaltet beim Einrichten des Upscalers auch das spieleigene FSR 2 ein, denn ohne gab es nichts zu skalieren. Hattest du es schon installiert, greift es beim nächsten Start des Spiels.
* In The Witcher 3 mit AMD-Grafikkarte wird die Szene nicht mehr schwarz: Das Spiel bleibt auf AMD FSR und die Frame-Generierung übernimmt Mako. Beim Entfernen kommen deine Spieleinstellungen genau so zurück, wie sie waren.
* In Darktide wird der Upscaler neben dem Spiel installiert statt neben dem Shader-Compiler. Reparieren richtet bestehende Installationen.
* Nicht-Steam-Verknüpfungen erscheinen in Upscaler innerhalb einer Sekunde, auch bei Bibliotheken mit Hunderten davon.
* Löschst du die Startoptionen, die Panel de Control für Mako setzt, von Hand, kommen sie beim Speichern der Frame-Generierung zurück, ohne deine eigenen anzutasten.
* Upscaler sagt dir, wenn eine Steam-Bibliothek auf einer SD-Karte oder einem Laufwerk liegt, das nicht eingehängt ist, statt ihre Spiele ohne Erklärung wegzulassen.
* Wenn du nach einem Update auf Decky neu starten drückst, wechselt der Knopf sofort zu Decky wird neu gestartet. Klappt der Neustart nicht, kannst du ihn noch einmal drücken.
* Der Ambient-Hintergrund mischt nicht mehr die Bilder von zwei Spielen gleichzeitig, wenn er Bilder aus deiner Bibliothek wechselt.
* Kann der Trailer eines Spiels nicht abgespielt werden, kehrt die Startseite zu ihrem gewohnten Hintergrund zurück, statt schwarz zu bleiben.

### Português (Brasil)

* O HUD v2 agora aparece sobre os jogos na versão beta (Preview) da Steam. Antes ele não aparecia e o seu botão ficava desativado.
* No Bazzite, o HUD de sempre não some mais quando você sai de um jogo.
* Red Dead Redemption 2 também ativa o FSR 2 do próprio jogo quando você configura o escalador, porque sem ele não havia nada para escalar. Se você já tinha instalado, isso é aplicado na próxima vez que abrir o jogo.
* Em The Witcher 3 com placa de vídeo AMD, a cena não fica mais preta: o jogo continua no AMD FSR e a geração de quadros fica com o Mako. Ao remover, as configurações do jogo voltam exatamente como estavam.
* Em Darktide, o escalador é instalado junto ao jogo e não junto ao compilador de shaders. Reparar corrige as instalações que você já tinha.
* Os atalhos que não são da Steam aparecem no Upscalers em um segundo, mesmo com bibliotecas que têm centenas deles.
* Se você apagar à mão as opções de inicialização que o Panel de Control coloca para o Mako, elas voltam quando você salva a geração de quadros, sem mexer nas suas.
* O Upscalers avisa quando uma biblioteca da Steam está num cartão SD ou disco não montado, em vez de deixar os jogos dela de fora sem explicação.
* Ao tocar em Reiniciar o Decky depois de uma atualização, o botão muda na hora para Reiniciando o Decky. Se o reinício não acontecer, você pode tocar de novo.
* O fundo do Ambient não mistura mais as imagens de dois jogos ao mesmo tempo quando alterna imagens da sua biblioteca.
* Se o trailer de um jogo não puder ser reproduzido, o Início volta ao fundo de sempre em vez de ficar preto.

### Français

* Le HUD v2 s'affiche maintenant par-dessus les jeux avec la version bêta (Preview) de Steam. Avant, il n'apparaissait jamais et son interrupteur était désactivé.
* Sous Bazzite, le HUD habituel ne disparaît plus quand vous quittez un jeu.
* Red Dead Redemption 2 active aussi le FSR 2 du jeu quand vous configurez l'upscaler, car sans lui il n'y avait rien à mettre à l'échelle. Si vous l'aviez déjà installé, c'est appliqué la prochaine fois que vous lancez le jeu.
* Dans The Witcher 3 avec une carte graphique AMD, la scène ne devient plus noire : le jeu reste sur AMD FSR et la génération d'images est faite par Mako. En le retirant, vos réglages du jeu reviennent exactement comme avant.
* Dans Darktide, l'upscaler s'installe à côté du jeu et plus à côté du compilateur de shaders. Réparer corrige les installations que vous aviez déjà.
* Les raccourcis qui ne viennent pas de Steam apparaissent dans Upscalers en une seconde, même avec des bibliothèques qui en contiennent des centaines.
* Si vous supprimez à la main les options de lancement que Panel de Control met pour Mako, elles reviennent quand vous enregistrez la génération d'images, sans toucher aux vôtres.
* Upscalers vous prévient quand une bibliothèque Steam se trouve sur une carte SD ou un disque non monté, au lieu de laisser ses jeux de côté sans explication.
* Quand vous appuyez sur Redémarrer Decky après une mise à jour, le bouton passe tout de suite à Redémarrage de Decky. Si le redémarrage ne se fait pas, vous pouvez appuyer de nouveau.
* Le fond Ambient ne mélange plus les images de deux jeux à la fois quand il fait défiler les images de votre bibliothèque.
* Si la bande-annonce d'un jeu ne peut pas être lue, l'Accueil revient à son fond habituel au lieu de rester noir.

## [0.107.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.106.0...panel-de-control-v0.107.0) (2026-12-10)


### Español

* Llega el HUD v2, un HUD de rendimiento nuevo que dibuja Panel de Control. Se activa en la sección HUD y el HUD de siempre se apaga solo, así que nunca salen los dos a la vez. Es experimental.
* 9 plantillas que eligen qué datos se ven y dónde, colocadas en los huecos que suelen dejar los juegos, y 34 estilos que cambian el aspecto de toda la plantilla sin mover nada de sitio: velocímetro, widgets, cristal, tubos Nixie, pantalla LCD y muchos más. Los colores de aviso se mantienen en todos.
* El HUD se sigue viendo sobre el juego con el menú de acceso rápido abierto, así que al cambiar de plantilla o de estilo ves el resultado al momento.
* Editor a pantalla completa para crear tus propios diseños con el mando: piezas, formas, fuentes, colores que cambian según el valor, capas, deshacer y rehacer. Usa de fondo tus capturas de Steam y puedes compartir tus diseños con un código.
* Si tu equipo no tiene un sensor, como la batería en un PC de sobremesa, esas piezas se ocultan y la plantilla se recoloca para que siga equilibrada.
* La sección HUD tiene Reportar un problema con la categoría del HUD ya elegida.
* Los diálogos de confirmación de Panel de Control se ven como los de Steam con el tema que tengas activo.
* En el editor, el nombre de una opción ya no se parte a mitad de palabra cuando el tema usa letra grande: el valor de al lado se acorta con puntos suspensivos.

### English

* HUD v2 is here: a new performance HUD drawn by Panel de Control. Turn it on in the HUD section and the classic HUD switches off by itself, so the two never show at once. It is experimental.
* 9 templates that choose what you see and where, placed in the spots games usually leave free, and 34 styles that change the look of the whole template without moving anything: speedometer, widgets, glass, Nixie tubes, LCD screen and many more. Warning colors are kept in all of them.
* The HUD stays visible over the game while the quick access menu is open, so you see a template or style change right away.
* Full-screen editor to build your own designs with the controller: pieces, shapes, fonts, colors that change with the value, layers, undo and redo. It uses your Steam screenshots as the background, and you can share your designs with a code.
* If your device lacks a sensor, like the battery on a desktop PC, those pieces are hidden and the template rearranges itself to stay balanced.
* The HUD section has Report a problem with the HUD category already picked.
* Panel de Control's confirmation dialogs look like Steam's with whatever theme you have active.
* In the editor, an option's name no longer breaks mid-word when the theme uses a large font: the value next to it is shortened with an ellipsis instead.

### Italiano

* Arriva l'HUD v2, un nuovo HUD delle prestazioni disegnato da Panel de Control. Si attiva nella sezione HUD e l'HUD di sempre si spegne da solo, così non compaiono mai tutti e due insieme. È sperimentale.
* 9 modelli che scelgono quali dati vedere e dove, sistemati negli spazi che i giochi di solito lasciano liberi, e 34 stili che cambiano l'aspetto di tutto il modello senza spostare nulla: tachimetro, widget, vetro, tubi Nixie, schermo LCD e molti altri. I colori di avviso restano in tutti.
* L'HUD resta visibile sopra il gioco con il menu di accesso rapido aperto, così vedi subito il cambio di modello o di stile.
* Editor a schermo intero per creare i tuoi design con il controller: elementi, forme, caratteri, colori che cambiano in base al valore, livelli, annulla e ripeti. Usa come sfondo i tuoi screenshot di Steam e puoi condividere i tuoi design con un codice.
* Se il tuo dispositivo non ha un sensore, come la batteria su un PC fisso, quegli elementi si nascondono e il modello si risistema per restare equilibrato.
* La sezione HUD ha Segnala un problema con la categoria dell'HUD già scelta.
* Le finestre di conferma di Panel de Control si vedono come quelle di Steam con il tema che hai attivo.
* Nell'editor, il nome di un'opzione non si spezza più a metà parola quando il tema usa caratteri grandi: il valore accanto si accorcia con i puntini di sospensione.

### Deutsch

* Das HUD v2 ist da: ein neues Leistungs-HUD, das Panel de Control selbst zeichnet. Du schaltest es im Bereich HUD ein, und das gewohnte HUD geht von selbst aus, sodass nie beide gleichzeitig erscheinen. Es ist experimentell.
* 9 Vorlagen, die festlegen, welche Daten du wo siehst, platziert in den Lücken, die Spiele meist frei lassen, und 34 Stile, die das Aussehen der ganzen Vorlage ändern, ohne etwas zu verschieben: Tacho, Widgets, Glas, Nixie-Röhren, LCD-Anzeige und viele mehr. Die Warnfarben bleiben in allen erhalten.
* Das HUD bleibt über dem Spiel sichtbar, während das Schnellzugriffsmenü offen ist, sodass du einen Wechsel von Vorlage oder Stil sofort siehst.
* Vollbild-Editor, um mit dem Controller eigene Designs zu bauen: Elemente, Formen, Schriften, Farben, die sich je nach Wert ändern, Ebenen, Rückgängig und Wiederholen. Als Hintergrund dienen deine Steam-Screenshots, und du kannst deine Designs per Code teilen.
* Fehlt deinem Gerät ein Sensor, etwa der Akku bei einem Desktop-PC, werden diese Elemente ausgeblendet und die Vorlage ordnet sich neu, damit sie ausgewogen bleibt.
* Der Bereich HUD hat Problem melden mit der bereits gewählten HUD-Kategorie.
* Die Bestätigungsdialoge von Panel de Control sehen mit deinem aktiven Theme aus wie die von Steam.
* Im Editor wird der Name einer Option nicht mehr mitten im Wort umbrochen, wenn das Theme eine große Schrift nutzt: Stattdessen wird der Wert daneben mit Auslassungspunkten gekürzt.

### Português (Brasil)

* Chegou o HUD v2, um HUD de desempenho novo desenhado pelo Panel de Control. Ele é ativado na seção HUD e o HUD de sempre se desliga sozinho, então os dois nunca aparecem ao mesmo tempo. É experimental.
* 9 modelos que escolhem quais dados aparecem e onde, colocados nos espaços que os jogos costumam deixar livres, e 34 estilos que mudam o visual do modelo inteiro sem tirar nada do lugar: velocímetro, widgets, vidro, tubos Nixie, tela LCD e muito mais. As cores de alerta continuam em todos.
* O HUD continua aparecendo sobre o jogo com o menu de acesso rápido aberto, então você vê na hora a troca de modelo ou de estilo.
* Editor em tela cheia para criar seus próprios designs com o controle: peças, formas, fontes, cores que mudam conforme o valor, camadas, desfazer e refazer. Ele usa suas capturas da Steam como fundo e você pode compartilhar seus designs com um código.
* Se o seu aparelho não tem um sensor, como a bateria em um PC de mesa, essas peças são ocultadas e o modelo se reorganiza para continuar equilibrado.
* A seção HUD tem Relatar um problema com a categoria do HUD já escolhida.
* As janelas de confirmação do Panel de Control aparecem como as da Steam com o tema que você tiver ativo.
* No editor, o nome de uma opção não quebra mais no meio da palavra quando o tema usa letra grande: o valor ao lado é encurtado com reticências.

### Français

* Voici le HUD v2, un nouveau HUD de performances dessiné par Panel de Control. Il s'active dans la section HUD et le HUD habituel se coupe tout seul, donc les deux ne s'affichent jamais en même temps. Il est expérimental.
* 9 modèles qui choisissent quelles données s'affichent et où, placés dans les zones que les jeux laissent souvent libres, et 34 styles qui changent l'apparence de tout le modèle sans rien déplacer : compteur de vitesse, widgets, verre, tubes Nixie, écran LCD et bien d'autres. Les couleurs d'alerte restent dans tous.
* Le HUD reste visible par-dessus le jeu quand le menu d'accès rapide est ouvert, donc un changement de modèle ou de style se voit tout de suite.
* Éditeur plein écran pour créer vos propres designs à la manette : éléments, formes, polices, couleurs qui changent selon la valeur, calques, annuler et rétablir. Il utilise vos captures Steam en arrière-plan et vous pouvez partager vos designs avec un code.
* Si votre appareil n'a pas un capteur, comme la batterie sur un PC fixe, ces éléments sont masqués et le modèle se réorganise pour rester équilibré.
* La section HUD propose Signaler un problème avec la catégorie HUD déjà choisie.
* Les fenêtres de confirmation de Panel de Control ressemblent à celles de Steam avec le thème que vous avez activé.
* Dans l'éditeur, le nom d'une option ne se coupe plus au milieu d'un mot quand le thème utilise une grande police : la valeur à côté est raccourcie avec des points de suspension.

## [0.106.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.105.0...panel-de-control-v0.106.0) (2026-12-08)


### Español

* Los temas ya funcionan en la beta de Steam igual que en la versión estable, en Linux y en Windows. Steam ha cambiado por dentro los nombres de casi todos los elementos de su interfaz, y Panel de Control los traduce para que cada tema se vea como siempre en las dos versiones. Para verlos completos en la beta hay que actualizar también los temas. En Linux, la beta de Steam necesita Decky 4, que aún está en pruebas (se instala eligiendo la opción Prerelease en el instalador de Decky del modo escritorio).
* Los temas de teclado se ven igual en la beta de Steam sin tener que actualizarlos.
* Con Decky 4, la pestaña de Panel de Control vuelve a salir en el menú rápido, y las pestañas de Steam que ocultas o reordenas se quedan como las dejaste.
* En Windows, si una versión nueva de Steam aún no es compatible del todo con los temas, la página de Temas te avisa de que pueden verse incompletos hasta la próxima actualización de Panel de Control.

### English

* Themes now work on the Steam beta just like on the stable version, on Linux and Windows. Steam renamed almost every element of its interface under the hood, and Panel de Control translates those names so each theme looks the same as always on both versions. To see them complete on the beta, update your themes too. On Linux, the Steam beta needs Decky 4, which is still in testing (install it by choosing the Prerelease option in the Decky installer in desktop mode).
* Keyboard themes look the same on the Steam beta without needing an update.
* With Decky 4, the Panel de Control tab shows up again in the quick access menu, and the Steam tabs you hide or reorder stay the way you left them.
* On Windows, if a new Steam version is not fully compatible with themes yet, the Themes page tells you they may look incomplete until the next Panel de Control update.

### Italiano

* Ora i temi funzionano nella beta di Steam proprio come nella versione stabile, su Linux e su Windows. Steam ha cambiato dietro le quinte i nomi di quasi tutti gli elementi della sua interfaccia, e Panel de Control li traduce perché ogni tema si veda come sempre in entrambe le versioni. Per vederli completi nella beta bisogna aggiornare anche i temi. Su Linux, la beta di Steam richiede Decky 4, che è ancora in prova (si installa scegliendo l'opzione Prerelease nell'installer di Decky in modalità desktop).
* I temi della tastiera si vedono uguali nella beta di Steam senza doverli aggiornare.
* Con Decky 4, la scheda di Panel de Control torna a comparire nel menu di accesso rapido, e le schede di Steam che nascondi o riordini restano come le hai lasciate.
* Su Windows, se una nuova versione di Steam non è ancora del tutto compatibile con i temi, la pagina Temi ti avvisa che potrebbero vedersi incompleti fino al prossimo aggiornamento di Panel de Control.

### Deutsch

* Themes funktionieren jetzt in der Steam-Beta genauso wie in der stabilen Version, unter Linux und Windows. Steam hat intern die Namen fast aller Elemente seiner Oberfläche geändert, und Panel de Control übersetzt sie, damit jedes Theme in beiden Versionen aussieht wie immer. Damit sie in der Beta vollständig erscheinen, müssen auch die Themes aktualisiert werden. Unter Linux braucht die Steam-Beta Decky 4, das noch in der Testphase ist (du installierst es, indem du im Decky-Installer im Desktopmodus die Option Prerelease wählst).
* Tastatur-Themes sehen in der Steam-Beta gleich aus, ohne dass du sie aktualisieren musst.
* Mit Decky 4 erscheint der Tab von Panel de Control wieder im Schnellzugriffsmenü, und die Steam-Tabs, die du ausblendest oder umsortierst, bleiben so, wie du sie eingestellt hast.
* Unter Windows weist dich die Seite Themes darauf hin, wenn eine neue Steam-Version noch nicht vollständig mit Themes kompatibel ist. Sie können dann bis zum nächsten Update von Panel de Control unvollständig aussehen.

### Português (Brasil)

* Os temas agora funcionam na beta da Steam do mesmo jeito que na versão estável, no Linux e no Windows. A Steam mudou por dentro os nomes de quase todos os elementos da interface, e o Panel de Control traduz esses nomes para que cada tema apareça como sempre nas duas versões. Para vê-los completos na beta, atualize também os temas. No Linux, a beta da Steam precisa do Decky 4, que ainda está em testes (ele é instalado escolhendo a opção Prerelease no instalador do Decky no modo desktop).
* Os temas de teclado aparecem iguais na beta da Steam sem precisar atualizá-los.
* Com o Decky 4, a aba do Panel de Control volta a aparecer no menu de acesso rápido, e as abas da Steam que você esconde ou reordena ficam do jeito que você deixou.
* No Windows, se uma versão nova da Steam ainda não for totalmente compatível com os temas, a página Temas avisa que eles podem aparecer incompletos até a próxima atualização do Panel de Control.

### Français

* Les thèmes fonctionnent maintenant dans la bêta de Steam comme dans la version stable, sous Linux et sous Windows. Steam a changé en interne les noms de presque tous les éléments de son interface, et Panel de Control les traduit pour que chaque thème s'affiche comme toujours dans les deux versions. Pour les voir complets dans la bêta, mettez aussi vos thèmes à jour. Sous Linux, la bêta de Steam a besoin de Decky 4, qui est encore en test (il s'installe en choisissant l'option Prerelease dans l'installateur de Decky en mode bureau).
* Les thèmes de clavier s'affichent pareil dans la bêta de Steam sans avoir à les mettre à jour.
* Avec Decky 4, l'onglet de Panel de Control réapparaît dans le menu d'accès rapide, et les onglets de Steam que vous masquez ou réorganisez restent comme vous les avez laissés.
* Sous Windows, si une nouvelle version de Steam n'est pas encore entièrement compatible avec les thèmes, la page Thèmes vous prévient qu'ils peuvent paraître incomplets jusqu'à la prochaine mise à jour de Panel de Control.

## [0.105.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.104.0...panel-de-control-v0.105.0) (2026-12-07)


### Español

* Skyrim Special Edition ya se puede escalar en Linux desde su ficha en Escaladores. Panel de Control te pide los mods que necesita (SKSE, Address Library y Engine Fixes) y, al pulsar Activar, deja el juego listo para arrancar con SKSE y Community Shaders.
* Si cambias o quitas la generación de frames, se conservan los ajustes que hubieras puesto a mano. Si una instalación falla a medias, puedes reintentarla y lo que tenías antes vuelve a su sitio.
* La banda sonora del juego ya no sigue sonando por debajo de los temas que dibujan su propio Inicio.
* Al apagar o cambiar de tema, Panel de Control libera todo lo que el tema estaba usando.

### English

* Skyrim Special Edition can now be upscaled on Linux from its page in Upscalers. Panel de Control asks for the mods it needs (SKSE, Address Library and Engine Fixes) and, when you press Turn on, sets the game up to start with SKSE and Community Shaders.
* If you change or remove frame generation, the settings you made by hand are kept. If an install fails halfway, you can retry it and what you had before is put back.
* The game soundtrack no longer keeps playing under themes that draw their own Home.
* When you turn off or switch themes, Panel de Control frees everything the theme was using.

### Italiano

* Ora Skyrim Special Edition si può scalare su Linux dalla sua scheda in Upscaler. Panel de Control ti chiede le mod di cui ha bisogno (SKSE, Address Library ed Engine Fixes) e, quando premi Attiva, prepara il gioco per avviarsi con SKSE e Community Shaders.
* Se cambi o togli la generazione di frame, le impostazioni che avevi messo a mano restano. Se un'installazione si interrompe a metà, puoi riprovare e ciò che avevi prima torna al suo posto.
* La colonna sonora del gioco non continua più a suonare sotto i temi che disegnano la propria Home.
* Quando spegni o cambi tema, Panel de Control libera tutto ciò che il tema stava usando.

### Deutsch

* Skyrim Special Edition lässt sich unter Linux jetzt über seine Seite in Upscaler hochskalieren. Panel de Control fragt nach den nötigen Mods (SKSE, Address Library und Engine Fixes) und richtet das Spiel beim Tippen auf Aktivieren so ein, dass es mit SKSE und Community Shaders startet.
* Wenn du die Frame-Generierung änderst oder entfernst, bleiben deine von Hand gesetzten Einstellungen erhalten. Bricht eine Installation mittendrin ab, kannst du es erneut versuchen, und dein vorheriger Stand wird wiederhergestellt.
* Der Soundtrack des Spiels läuft nicht mehr unter Themes weiter, die ihren eigenen Startbildschirm zeichnen.
* Wenn du ein Theme ausschaltest oder wechselst, gibt Panel de Control alles frei, was das Theme benutzt hat.

### Português (Brasil)

* Agora dá para usar upscaling no Skyrim Special Edition no Linux pela página dele em Upscalers. O Panel de Control pede os mods de que ele precisa (SKSE, Address Library e Engine Fixes) e, ao tocar em Ativar, deixa o jogo pronto para iniciar com SKSE e Community Shaders.
* Se você mudar ou remover a geração de quadros, as configurações que você fez à mão são mantidas. Se uma instalação falhar no meio, dá para tentar de novo e o que você tinha antes volta ao lugar.
* A trilha sonora do jogo não continua mais tocando por baixo dos temas que desenham a própria tela inicial.
* Ao desligar ou trocar de tema, o Panel de Control libera tudo o que o tema estava usando.

### Français

* Skyrim Special Edition peut maintenant profiter de l'upscaling sous Linux depuis sa fiche dans Upscalers. Panel de Control vous demande les mods nécessaires (SKSE, Address Library et Engine Fixes) et, quand vous appuyez sur Activer, prépare le jeu pour qu'il démarre avec SKSE et Community Shaders.
* Si vous changez ou retirez la génération d'images, les réglages faits à la main sont conservés. Si une installation échoue en cours de route, vous pouvez la relancer et ce que vous aviez avant est remis en place.
* La bande-son du jeu ne continue plus de jouer sous les thèmes qui dessinent leur propre accueil.
* Quand vous désactivez ou changez de thème, Panel de Control libère tout ce que le thème utilisait.

## [0.104.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.103.0...panel-de-control-v0.104.0) (2026-12-05)


### Español

* Pulsar Activar en Escaladores ahora es más automático. Si para tu juego y tu equipo hay una combinación ya probada, la ficha empieza con ella.
* Si una actualización del juego pisa los archivos del escalador, Panel de Control lo vuelve a instalar solo, una vez, con el juego cerrado y con tus mismos ajustes.
* Si una versión de OptiScaler hace que el juego se cierre o que FSR 4 acabe funcionando como FSR 3, Panel de Control prueba sola otra versión en la siguiente partida y te lo dice. Si ninguna funciona, deja todo como estaba.
* Nueva generación de frames HelixSR-FG ×2 en los juegos que traen la de DLSS. El banner sobre el juego dice si está preparada o cargada, nunca que genera sin pruebas.
* Nueva opción Vulkan nativo, en pruebas, para juegos Vulkan donde FSR 4 no recibía la imagen. En DOOM: The Dark Ages pasa de cerrarse a funcionar con FSR 4.
* OptiScaler, HelixSR y la generación de frames de Apex están al día. FSR 4.1.2 llega de forma oficial a más gráficas AMD y la de Apex ya funciona en juegos HDR.
* La versión de FSR que ves es la que corre de verdad. Donde antes ponía FSR 4.1.1 ahora pone FSR 4.1.2 INT8, y si el juego cae a FSR 3, la ficha y el banner sobre el juego lo dicen.
* Si Steam apunta a una carpeta del juego que ya no existe, ahora puedes elegir el .exe a mano en vez de quedarte sin opciones.
* Si ya usas el FSR 4 o la generación de frames de GE-Proton, Panel de Control te pregunta antes de sustituirlos y los deja como estaban al quitar el escalador.
* Final Fantasy XV ya se puede escalar con FSR 4 con un solo botón. Al quitarlo, ReShade vuelve a tus ajustes de antes.
* Si usas Mako también desde otra herramienta, Panel de Control ya no pisa su configuración: cada juego tiene su propio perfil.
* Algunas versiones de FSR no llegaban a instalarse en ciertos sistemas porque no se podía descomprimir el paquete. Ya se instalan bien.
* En las gráficas Intel Arc compatibles ya se puede usar la generación de frames XeFG, también en juegos que traen una versión antigua.
* En Windows, elegir a mano el ejecutable de un juego en Escaladores vuelve a funcionar.
* En Escaladores, los valores de los selectores ya no salen cortados cuando el menú rápido es más grande, como durante una partida.
* Al moverte con el mando por Escaladores, las filas ya no cambian de tamaño, y en Comparar el botón B te devuelve donde estabas.
* El aviso de reiniciar el juego tras cambiar Mako solo aparece cuando de verdad hace falta.

### English

* Turning on an upscaler in Upscalers is now more automatic. If there is an already tested setup for your game and your device, the game page starts with it.
* If a game update overwrites the upscaler files, Panel de Control installs it again on its own, once, with the game closed and with your same settings.
* If an OptiScaler version makes the game close or makes FSR 4 end up running as FSR 3, Panel de Control tries another version by itself on the next play session and tells you. If none works, it puts everything back as it was.
* New HelixSR-FG ×2 frame generation in games that ship DLSS frame generation. The in-game banner says whether it is ready or loaded, never that it is generating without proof.
* New Native Vulkan option, in testing, for Vulkan games where FSR 4 was not getting the image. DOOM: The Dark Ages goes from closing to working with FSR 4.
* OptiScaler, HelixSR and Apex frame generation are up to date. FSR 4.1.2 officially reaches more AMD graphics, and Apex frame generation now works in HDR games.
* The FSR version you see is the one that really runs. Where it used to say FSR 4.1.1 it now says FSR 4.1.2 INT8, and if the game falls back to FSR 3, the game page and the in-game banner say so.
* If Steam points to a game folder that no longer exists, you can now pick the .exe by hand instead of being left with no options.
* If you already use GE-Proton's FSR 4 or frame generation, Panel de Control asks before replacing them and puts them back when you remove the upscaler.
* Final Fantasy XV can now be upscaled with FSR 4 with a single button. Removing it brings ReShade back to your previous settings.
* If you also use Mako from another tool, Panel de Control no longer overwrites its settings: each game has its own profile.
* Some FSR versions failed to install on certain systems because the package could not be unpacked. They install fine now.
* Supported Intel Arc graphics can now use XeFG frame generation, also in games that ship an older version.
* On Windows, picking a game's executable by hand in Upscalers works again.
* In Upscalers, picker values are no longer cut off when the quick access menu is bigger, like during a game.
* When you move through Upscalers with the controller, rows no longer change size, and in Compare the B button takes you back where you were.
* The notice to restart the game after changing Mako only shows up when it is really needed.

### Italiano

* Premere Attiva in Upscaler ora è più automatico. Se per il tuo gioco e il tuo dispositivo c'è una combinazione già provata, la scheda parte da quella.
* Se un aggiornamento del gioco sovrascrive i file dell'upscaler, Panel de Control lo reinstalla da solo, una volta, a gioco chiuso e con le stesse impostazioni.
* Se una versione di OptiScaler fa chiudere il gioco o fa finire FSR 4 a funzionare come FSR 3, Panel de Control prova da solo un'altra versione alla partita successiva e te lo dice. Se nessuna funziona, rimette tutto com'era.
* Nuova generazione di frame HelixSR-FG ×2 nei giochi che hanno quella di DLSS. Il banner sul gioco dice se è pronta o caricata, mai che sta generando senza prove.
* Nuova opzione Vulkan nativo, in prova, per i giochi Vulkan in cui FSR 4 non riceveva l'immagine. DOOM: The Dark Ages passa dal chiudersi al funzionare con FSR 4.
* OptiScaler, HelixSR e la generazione di frame di Apex sono aggiornati. FSR 4.1.2 arriva ufficialmente su più schede AMD e quella di Apex ora funziona nei giochi HDR.
* La versione di FSR che vedi è quella che gira davvero. Dove prima c'era FSR 4.1.1 ora c'è FSR 4.1.2 INT8, e se il gioco ripiega su FSR 3, la scheda e il banner sul gioco lo dicono.
* Se Steam punta a una cartella del gioco che non esiste più, ora puoi scegliere l'.exe a mano invece di restare senza opzioni.
* Se usi già FSR 4 o la generazione di frame di GE-Proton, Panel de Control ti chiede prima di sostituirli e li rimette com'erano quando togli l'upscaler.
* Final Fantasy XV ora si può scalare con FSR 4 con un solo pulsante. Togliendolo, ReShade torna alle tue impostazioni di prima.
* Se usi Mako anche da un altro strumento, Panel de Control non sovrascrive più la sua configurazione: ogni gioco ha il suo profilo.
* Alcune versioni di FSR non si installavano su certi sistemi perché il pacchetto non si poteva estrarre. Ora si installano bene.
* Sulle schede Intel Arc compatibili ora si può usare la generazione di frame XeFG, anche nei giochi che ne hanno una versione vecchia.
* Su Windows, scegliere a mano l'eseguibile di un gioco in Upscaler funziona di nuovo.
* In Upscaler, i valori dei selettori non vengono più tagliati quando il menu rapido è più grande, come durante una partita.
* Muovendoti con il controller in Upscaler, le righe non cambiano più dimensione, e in Confronta il tasto B ti riporta dov'eri.
* L'avviso di riavviare il gioco dopo aver cambiato Mako compare solo quando serve davvero.

### Deutsch

* Aktivieren in Upscaler ist jetzt automatischer. Gibt es für dein Spiel und dein Gerät eine bereits getestete Kombination, startet die Spielseite damit.
* Überschreibt ein Spielupdate die Upscaler-Dateien, installiert Panel de Control ihn von selbst neu, einmal, bei geschlossenem Spiel und mit deinen Einstellungen.
* Wenn eine OptiScaler-Version das Spiel schließt oder FSR 4 am Ende wie FSR 3 läuft, probiert Panel de Control beim nächsten Spielen von selbst eine andere Version und sagt es dir. Funktioniert keine, bleibt alles wie vorher.
* Neue Frame-Generierung HelixSR-FG ×2 in Spielen, die DLSS-Frame-Generierung mitbringen. Das Banner im Spiel zeigt, ob sie bereit oder geladen ist, und behauptet nie ohne Beleg, dass sie generiert.
* Neue Option Natives Vulkan, im Test, für Vulkan-Spiele, in denen FSR 4 das Bild nicht bekam. DOOM: The Dark Ages stürzt nicht mehr ab und läuft mit FSR 4.
* OptiScaler, HelixSR und die Frame-Generierung von Apex sind aktuell. FSR 4.1.2 kommt offiziell auf mehr AMD-Grafikchips, und die von Apex funktioniert jetzt in HDR-Spielen.
* Die angezeigte FSR-Version ist die, die wirklich läuft. Wo vorher FSR 4.1.1 stand, steht jetzt FSR 4.1.2 INT8, und fällt das Spiel auf FSR 3 zurück, sagen es Spielseite und Banner im Spiel.
* Zeigt Steam auf einen Spielordner, den es nicht mehr gibt, kannst du die .exe jetzt von Hand wählen, statt ohne Optionen dazustehen.
* Nutzt du schon FSR 4 oder die Frame-Generierung von GE-Proton, fragt Panel de Control, bevor es sie ersetzt, und stellt sie beim Entfernen des Upscalers wieder her.
* Final Fantasy XV lässt sich jetzt mit einem Knopf per FSR 4 hochskalieren. Beim Entfernen kehrt ReShade zu deinen vorherigen Einstellungen zurück.
* Wenn du Mako auch über ein anderes Werkzeug nutzt, überschreibt Panel de Control dessen Einstellungen nicht mehr: Jedes Spiel hat sein eigenes Profil.
* Manche FSR-Versionen ließen sich auf einigen Systemen nicht installieren, weil das Paket nicht entpackt werden konnte. Jetzt klappt es.
* Auf unterstützten Intel-Arc-Grafikchips gibt es jetzt XeFG-Frame-Generierung, auch in Spielen mit einer älteren Version.
* Unter Windows funktioniert es wieder, in Upscaler die ausführbare Datei eines Spiels von Hand zu wählen.
* In Upscaler werden die Werte der Auswahlfelder nicht mehr abgeschnitten, wenn das Schnellzugriffsmenü größer ist, etwa während eines Spiels.
* Wenn du dich mit dem Controller durch Upscaler bewegst, ändern die Zeilen nicht mehr ihre Größe, und in Vergleichen bringt dich B dorthin zurück, wo du warst.
* Der Hinweis, das Spiel nach einer Mako-Änderung neu zu starten, erscheint nur noch, wenn es wirklich nötig ist.

### Português (Brasil)

* Apertar Ativar em Upscalers agora é mais automático. Se existe uma combinação já testada para o seu jogo e o seu aparelho, a ficha começa com ela.
* Se uma atualização do jogo sobrescreve os arquivos do escalador, o Panel de Control instala de novo sozinho, uma vez, com o jogo fechado e com os mesmos ajustes.
* Se uma versão do OptiScaler faz o jogo fechar ou faz o FSR 4 acabar rodando como FSR 3, o Panel de Control tenta sozinho outra versão na próxima partida e avisa você. Se nenhuma funcionar, deixa tudo como estava.
* Nova geração de quadros HelixSR-FG ×2 nos jogos que trazem a do DLSS. O banner no jogo diz se ela está pronta ou carregada, nunca que está gerando sem provas.
* Nova opção Vulkan nativo, em teste, para jogos Vulkan em que o FSR 4 não recebia a imagem. DOOM: The Dark Ages deixa de fechar e funciona com FSR 4.
* OptiScaler, HelixSR e a geração de quadros da Apex estão atualizados. O FSR 4.1.2 chega oficialmente a mais placas AMD e a da Apex agora funciona em jogos HDR.
* A versão do FSR que você vê é a que roda de verdade. Onde antes aparecia FSR 4.1.1 agora aparece FSR 4.1.2 INT8, e se o jogo cair para FSR 3, a ficha e o banner no jogo avisam.
* Se a Steam aponta para uma pasta do jogo que não existe mais, agora você pode escolher o .exe na mão em vez de ficar sem opções.
* Se você já usa o FSR 4 ou a geração de quadros do GE-Proton, o Panel de Control pergunta antes de substituí-los e os devolve ao remover o escalador.
* Final Fantasy XV agora pode ser escalado com FSR 4 com um único botão. Ao remover, o ReShade volta aos seus ajustes anteriores.
* Se você também usa o Mako por outra ferramenta, o Panel de Control não sobrescreve mais a configuração dela: cada jogo tem seu próprio perfil.
* Algumas versões do FSR não chegavam a instalar em certos sistemas porque o pacote não podia ser descompactado. Agora instalam normalmente.
* Nas placas Intel Arc compatíveis já dá para usar a geração de quadros XeFG, também em jogos que trazem uma versão antiga.
* No Windows, escolher na mão o executável de um jogo em Upscalers voltou a funcionar.
* Em Upscalers, os valores dos seletores não aparecem mais cortados quando o menu de acesso rápido fica maior, como durante uma partida.
* Ao navegar com o controle por Upscalers, as linhas não mudam mais de tamanho, e em Comparar o botão B leva você de volta para onde estava.
* O aviso para reiniciar o jogo depois de mudar o Mako só aparece quando é realmente necessário.

### Français

* Appuyer sur Activer dans Upscalers est maintenant plus automatique. S'il existe une combinaison déjà testée pour votre jeu et votre appareil, la fiche commence avec elle.
* Si une mise à jour du jeu écrase les fichiers de l'upscaler, Panel de Control le réinstalle tout seul, une fois, jeu fermé et avec vos mêmes réglages.
* Si une version d'OptiScaler fait fermer le jeu ou fait tourner FSR 4 comme FSR 3, Panel de Control essaie tout seul une autre version à la partie suivante et vous le dit. Si aucune ne marche, tout revient comme avant.
* Nouvelle génération d'images HelixSR-FG ×2 dans les jeux qui proposent celle de DLSS. La bannière en jeu indique si elle est prête ou chargée, jamais qu'elle génère sans preuve.
* Nouvelle option Vulkan natif, en test, pour les jeux Vulkan où FSR 4 ne recevait pas l'image. DOOM : The Dark Ages ne se ferme plus et fonctionne avec FSR 4.
* OptiScaler, HelixSR et la génération d'images d'Apex sont à jour. FSR 4.1.2 arrive officiellement sur plus de cartes AMD, et celle d'Apex fonctionne maintenant dans les jeux HDR.
* La version de FSR affichée est celle qui tourne vraiment. Là où il y avait FSR 4.1.1, il y a maintenant FSR 4.1.2 INT8, et si le jeu revient à FSR 3, la fiche et la bannière en jeu le disent.
* Si Steam pointe vers un dossier de jeu qui n'existe plus, vous pouvez maintenant choisir l'.exe à la main au lieu de rester sans solution.
* Si vous utilisez déjà le FSR 4 ou la génération d'images de GE-Proton, Panel de Control vous demande avant de les remplacer et les remet en place quand vous retirez l'upscaler.
* Final Fantasy XV peut maintenant être mis à l'échelle avec FSR 4 en un seul bouton. En le retirant, ReShade retrouve vos réglages d'avant.
* Si vous utilisez aussi Mako depuis un autre outil, Panel de Control n'écrase plus sa configuration : chaque jeu a son propre profil.
* Certaines versions de FSR ne s'installaient pas sur certains systèmes parce que le paquet ne pouvait pas être décompressé. Elles s'installent bien maintenant.
* Sur les cartes Intel Arc compatibles, la génération d'images XeFG est maintenant disponible, y compris dans les jeux qui en ont une ancienne version.
* Sous Windows, choisir à la main l'exécutable d'un jeu dans Upscalers fonctionne de nouveau.
* Dans Upscalers, les valeurs des sélecteurs ne sont plus coupées quand le menu d'accès rapide est plus grand, comme pendant une partie.
* Quand vous naviguez dans Upscalers à la manette, les lignes ne changent plus de taille, et dans Comparer le bouton B vous ramène là où vous étiez.
* L'avis de redémarrer le jeu après un changement de Mako n'apparaît que lorsque c'est vraiment nécessaire.

## [0.103.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.102.0...panel-de-control-v0.103.0) (2026-12-03)


### Español

* Preparándonos para la salida de Blades, Deko, Neón y Vapor: en Temas ya tienen su portada y su descripción.
* Al cambiar una opción de un tema en CSS Loader, el cambio se ve en cuanto cierras el menú rápido o abres el teclado.
* En la ROG Ally con SteamOS, actualizar Panel de Control podía dejar el TDP como no disponible hasta reiniciar. Ya no pasa.

### English

* Getting ready for Blades, Deko, Neón and Vapor: they now have their cover and description in Themes.
* When you change a theme option in CSS Loader, it shows as soon as you close the quick access menu or open the keyboard.
* On the ROG Ally with SteamOS, updating Panel de Control could leave TDP unavailable until a restart. That no longer happens.

### Italiano

* Ci prepariamo all'arrivo di Blades, Deko, Neón e Vapor: in Temi hanno già la loro copertina e la loro descrizione.
* Quando cambi un'opzione di un tema in CSS Loader, la modifica si vede appena chiudi il menu rapido o apri la tastiera.
* Su ROG Ally con SteamOS, aggiornare Panel de Control poteva lasciare il TDP non disponibile fino al riavvio. Ora non succede più.

### Deutsch

* Wir bereiten Blades, Deko, Neón und Vapor vor: Unter Themes haben sie jetzt ihr Titelbild und ihre Beschreibung.
* Wenn du eine Theme-Option in CSS Loader änderst, siehst du sie, sobald du das Schnellzugriffsmenü schließt oder die Tastatur öffnest.
* Auf dem ROG Ally mit SteamOS konnte ein Update von Panel de Control die TDP bis zum Neustart unverfügbar machen. Das passiert nicht mehr.

### Português (Brasil)

* Preparando a chegada de Blades, Deko, Neón e Vapor: em Temas eles já têm capa e descrição.
* Ao mudar uma opção de um tema no CSS Loader, a mudança aparece assim que você fecha o menu de acesso rápido ou abre o teclado.
* No ROG Ally com SteamOS, atualizar o Panel de Control podia deixar o TDP indisponível até reiniciar. Isso não acontece mais.

### Français

* Nous préparons l'arrivée de Blades, Deko, Neón et Vapor : dans Thèmes, ils ont déjà leur image et leur description.
* Quand vous changez une option d'un thème dans CSS Loader, le changement apparaît dès que vous fermez le menu d'accès rapide ou ouvrez le clavier.
* Sur la ROG Ally sous SteamOS, mettre à jour Panel de Control pouvait rendre le TDP indisponible jusqu'au redémarrage. Ce n'est plus le cas.

## [0.102.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.101.3...panel-de-control-v0.102.0) (2026-12-02)


### Español

* En Linux, al enviar un reporte puedes elegir UI / Interfaz si el problema está en la propia interfaz de Panel de Control. El reporte indica que se abrió desde el menú rápido de Steam.

### English

* On Linux, choose UI / Interface when reporting a problem with the Panel de Control interface. The report also records that it was opened from the Steam quick access menu.

### Italiano

* Su Linux, quando invii una segnalazione, puoi scegliere Interfaccia se il problema riguarda l'interfaccia di Panel de Control. La segnalazione indica anche che è stata aperta dal menu rapido di Steam.

### Deutsch

* Unter Linux kannst du beim Senden eines Berichts Benutzeroberfläche wählen, wenn das Problem die Oberfläche von Panel de Control betrifft. Der Bericht hält außerdem fest, dass du ihn über das Steam-Schnellzugriffsmenü geöffnet hast.

### Português (Brasil)

* No Linux, ao enviar um relato, você pode escolher Interface se o problema for na interface do Panel de Control. O relato também registra que foi aberto pelo menu de acesso rápido da Steam.

### Français

* Sous Linux, vous pouvez choisir Interface pour signaler un problème avec l'interface de Panel de Control. Le rapport indique aussi qu'il a été ouvert depuis le menu d'accès rapide de Steam.

## [0.101.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.101.2...panel-de-control-v0.101.3) (2026-12-02)


### Español

* Si ya tenías un juego configurado con Lossless Scaling y la instalación quedó a medias, abre su ficha y pulsa Reparar en Generación de frames. Se conservan el multiplicador, los demás ajustes y las opciones de lanzamiento.

### English

* If you'd already set up Lossless Scaling for a game and the installation was left incomplete, open the game's page and select Repair under Frame generation. Your multiplier, other settings and launch options stay as they were.

### Italiano

* Se avevi già configurato Lossless Scaling per un gioco e l'installazione è rimasta incompleta, apri la scheda del gioco e premi Ripara in Generazione di frame. Il moltiplicatore, le altre impostazioni e le opzioni di avvio restano come prima.

### Deutsch

* Wenn du Lossless Scaling schon für ein Spiel eingerichtet hast und die Installation unvollständig ist, öffne die Seite des Spiels und wähle unter Frame Generation den Punkt Reparieren. Dein Multiplikator, die übrigen Einstellungen und die Startoptionen bleiben erhalten.

### Português (Brasil)

* Se você já tinha configurado o Lossless Scaling para um jogo e a instalação ficou pela metade, abra a página do jogo e selecione Reparar em Geração de quadros. O multiplicador, os outros ajustes e as opções de inicialização ficam como estavam.

### Français

* Si vous aviez déjà configuré Lossless Scaling pour un jeu et que l'installation est incomplète, ouvrez la fiche du jeu et sélectionnez Réparer dans Génération d'images. Vous gardez votre multiplicateur, vos autres réglages et vos options de lancement.

## [0.101.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.101.1...panel-de-control-v0.101.2) (2026-12-02)


### Español

* Si un juego se veía mal en HDR con Mako y no había forma de quitarlo, ahora cada juego tiene su opción HDR en Mako, apagada de serie. Solo aparece si tu pantalla tiene el HDR activado.
* Si tenías el plugin oficial de MAKO, Panel te avisa de que no es compatible y con Usar Panel de Control pasa el juego a su propio Mako, con el HDR apagado.
* La actualización de Mako ya no se queda atascada cuando GitHub limita las descargas: usa la versión verificada que trae el plugin.
* Si Panel te pedía conectar la JSAUX PIXEL con la pantalla ya enchufada, ahora la detecta aunque todavía no hayas elegido escena, y Mostrar en el panel pone la primera.
* Si la JSAUX PIXEL está enchufada pero no responde, Panel intenta recuperarla solo, te lo dice en vez de pedirte que la conectes y tienes un botón Reintentar.
* Las portadas de juego que no salían en la JSAUX PIXEL ya aparecen, también las de juegos que no son de Steam si les has puesto arte propio.
* La vista previa y las miniaturas de escenas ya no se salen de sus tarjetas, y la etiqueta de vista previa ya no tapa la escena.

### English

* If a game looked wrong in HDR with Mako and there was no way to turn it off, each game now has its own HDR option in Mako, off by default. It only shows up when your display has HDR turned on.
* If you had the official MAKO plugin, Panel tells you it isn't compatible, and Use Panel de Control moves the game to Panel's own Mako with HDR off.
* The Mako update no longer gets stuck when GitHub limits downloads: it uses the verified version that comes with the plugin.
* If Panel asked you to connect the JSAUX PIXEL while it was already plugged in, it now finds it even before you pick a scene, and Show on the display sets the first one.
* If the JSAUX PIXEL is plugged in but doesn't answer, Panel tries to bring it back by itself, tells you so instead of asking you to connect it, and gives you a Retry button.
* Game covers that didn't show up on the JSAUX PIXEL now appear, including non-Steam games if you gave them your own art.
* The preview and the scene thumbnails no longer spill out of their cards, and the preview label no longer covers the scene.

### Italiano

* Se un gioco si vedeva male in HDR con Mako e non c'era modo di toglierlo, ora ogni gioco ha la sua opzione HDR in Mako, spenta di default. Compare solo se il tuo schermo ha l'HDR attivo.
* Se avevi il plugin ufficiale di MAKO, Panel ti avvisa che non è compatibile e con Usa Panel de Control passa il gioco al suo Mako, con l'HDR spento.
* L'aggiornamento di Mako non si blocca più quando GitHub limita i download: usa la versione verificata inclusa nel plugin.
* Se Panel ti chiedeva di collegare il JSAUX PIXEL con lo schermo già attaccato, ora lo trova anche prima che tu scelga una scena, e Mostra sullo schermo imposta la prima.
* Se il JSAUX PIXEL è collegato ma non risponde, Panel prova a recuperarlo da solo, te lo dice invece di chiederti di collegarlo e hai un pulsante Riprova.
* Le copertine dei giochi che non comparivano sul JSAUX PIXEL ora si vedono, anche quelle dei giochi non Steam se gli hai messo una tua immagine.
* L'anteprima e le miniature delle scene non escono più dalle loro schede, e l'etichetta dell'anteprima non copre più la scena.

### Deutsch

* Wenn ein Spiel mit Mako in HDR falsch aussah und du es nicht abschalten konntest, hat jetzt jedes Spiel seine eigene HDR-Option in Mako, standardmäßig aus. Sie erscheint nur, wenn dein Bildschirm HDR eingeschaltet hat.
* Wenn du das offizielle MAKO-Plugin hattest, sagt dir Panel, dass es nicht kompatibel ist, und Panel de Control verwenden stellt das Spiel auf Panels eigenes Mako um, mit HDR aus.
* Das Mako-Update bleibt nicht mehr hängen, wenn GitHub Downloads begrenzt: Es nimmt die geprüfte Version, die im Plugin steckt.
* Wenn Panel dich bat, das JSAUX PIXEL anzuschließen, obwohl es schon steckte, findet es das Display jetzt auch, bevor du eine Szene wählst, und Auf dem Display zeigen setzt die erste.
* Wenn das JSAUX PIXEL angeschlossen ist, aber nicht antwortet, versucht Panel es selbst wiederherzustellen, sagt dir das, statt dich zum Anschließen aufzufordern, und gibt dir den Knopf Erneut versuchen.
* Spielcover, die auf dem JSAUX PIXEL fehlten, erscheinen jetzt, auch bei Nicht-Steam-Spielen, wenn du ihnen eigene Bilder gegeben hast.
* Vorschau und Szenen-Miniaturen ragen nicht mehr aus ihren Karten, und das Vorschau-Label verdeckt die Szene nicht mehr.

### Português (Brasil)

* Se um jogo ficava estranho em HDR com o Mako e não tinha como desligar, agora cada jogo tem sua própria opção de HDR no Mako, desligada por padrão. Ela só aparece se a sua tela estiver com o HDR ligado.
* Se você tinha o plugin oficial do MAKO, o Panel avisa que ele não é compatível, e Usar o Panel de Control passa o jogo para o Mako do próprio Panel, com o HDR desligado.
* A atualização do Mako não trava mais quando o GitHub limita os downloads: ela usa a versão verificada que vem com o plugin.
* Se o Panel pedia para conectar a JSAUX PIXEL com a tela já plugada, agora ele encontra a tela mesmo antes de você escolher uma cena, e Mostrar na tela coloca a primeira.
* Se a JSAUX PIXEL está plugada mas não responde, o Panel tenta recuperá-la sozinho, avisa você em vez de pedir para conectar e mostra um botão Tentar de novo.
* As capas de jogo que não apareciam na JSAUX PIXEL agora aparecem, inclusive as de jogos fora da Steam se você colocou uma arte sua.
* A prévia e as miniaturas das cenas não saem mais dos cartões, e a etiqueta da prévia não cobre mais a cena.

### Français

* Si un jeu s'affichait mal en HDR avec Mako sans moyen de le couper, chaque jeu a maintenant sa propre option HDR dans Mako, désactivée par défaut. Elle n'apparaît que si votre écran a le HDR activé.
* Si vous aviez le plugin officiel MAKO, Panel vous prévient qu'il n'est pas compatible, et Utiliser Panel de Control fait passer le jeu sur le Mako de Panel, avec le HDR coupé.
* La mise à jour de Mako ne reste plus bloquée quand GitHub limite les téléchargements : elle utilise la version vérifiée fournie avec le plugin.
* Si Panel vous demandait de brancher le JSAUX PIXEL alors qu'il l'était déjà, il le trouve maintenant même avant que vous choisissiez une scène, et Afficher sur l'écran met la première.
* Si le JSAUX PIXEL est branché mais ne répond pas, Panel essaie de le récupérer tout seul, vous le dit au lieu de vous demander de le brancher et vous propose un bouton Réessayer.
* Les jaquettes de jeux qui n'apparaissaient pas sur le JSAUX PIXEL s'affichent maintenant, y compris celles des jeux hors Steam si vous leur avez mis votre propre image.
* L'aperçu et les miniatures des scènes ne débordent plus de leurs cartes, et l'étiquette d'aperçu ne cache plus la scène.

## [0.101.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.101.0...panel-de-control-v0.101.1) (2026-12-01)


### Español

* Si seguías viendo Mako 5.0 aunque ya había salido la 5.5, ahora se actualiza bien. La actualización se quedaba esperando para siempre después de cerrar un juego, y con Lossless Scaling podía pasar lo mismo. Si no puede actualizarse sola, aparece el botón Actualizar a Mako 5.5, que te enseña la descarga y te dice qué lo impide si todavía no puede.
* El selector de generación de frames muestra la versión nueva en cuanto termina de actualizarse, en vez de quedarse con la anterior.

### English

* If you kept seeing Mako 5.0 even though 5.5 was out, it now updates properly. The update waited forever after you closed a game, and the same could happen with Lossless Scaling. If it can't update by itself, an Update to Mako 5.5 button shows up, shows the download and tells you what's stopping it if it can't update yet.
* The frame generation picker shows the new version as soon as the update finishes, instead of sticking to the old one.

### Italiano

* Se continuavi a vedere Mako 5.0 anche se era già uscito il 5.5, ora si aggiorna come si deve. L'aggiornamento restava in attesa per sempre dopo aver chiuso un gioco, e con Lossless Scaling poteva succedere lo stesso. Se non riesce ad aggiornarsi da solo, compare il pulsante Aggiorna a Mako 5.5, che ti mostra il download e ti dice cosa lo blocca se non può ancora farlo.
* Il selettore della generazione dei frame mostra la versione nuova appena finisce l'aggiornamento, invece di restare su quella vecchia.

### Deutsch

* Wenn du weiter Mako 5.0 gesehen hast, obwohl 5.5 schon draußen war, aktualisiert es sich jetzt richtig. Das Update wartete nach dem Beenden eines Spiels ewig, und bei Lossless Scaling konnte das Gleiche passieren. Kann es sich nicht selbst aktualisieren, erscheint der Knopf Auf Mako 5.5 aktualisieren, der dir den Download zeigt und sagt, was ihn noch blockiert.
* Die Auswahl der Frame-Generierung zeigt die neue Version, sobald das Update fertig ist, statt bei der alten zu bleiben.

### Português (Brasil)

* Se você continuava vendo o Mako 5.0 mesmo com o 5.5 já lançado, agora ele atualiza direito. A atualização ficava esperando para sempre depois de fechar um jogo, e com o Lossless Scaling podia acontecer o mesmo. Se ele não conseguir atualizar sozinho, aparece o botão Atualizar para Mako 5.5, que mostra o download e diz o que está impedindo se ainda não der.
* O seletor de geração de quadros mostra a versão nova assim que a atualização termina, em vez de ficar na antiga.

### Français

* Si vous voyiez toujours Mako 5.0 alors que la 5.5 était sortie, il se met maintenant à jour correctement. La mise à jour attendait indéfiniment après la fermeture d'un jeu, et la même chose pouvait arriver avec Lossless Scaling. S'il ne peut pas se mettre à jour tout seul, le bouton Mettre à jour vers Mako 5.5 apparaît, montre le téléchargement et vous dit ce qui le bloque s'il ne peut pas encore le faire.
* Le sélecteur de génération d'images affiche la nouvelle version dès que la mise à jour est terminée, au lieu de rester sur l'ancienne.

## [0.101.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.100.0...panel-de-control-v0.101.0) (2026-12-01)


### Español

* Los escaladores marcan con una estrella el modo y el modelo que hemos probado en cada juego con tu equipo, y ya vienen elegidos. Si el juego necesita un ajuste en su menú de gráficos, lo verás justo encima de Activar.
* Llega Mako 5.5, con un nuevo modelo de generación de frames que deja menos ghosting en los bordes de lo que se mueve rápido. Si ya tenías Mako 5, se actualiza solo. Además, los juegos tardan menos en arrancar la primera vez.
* El selector, la lista de juegos y el aviso dentro del juego te dicen qué versión de Mako tienes instalada.
* Los juegos con Luma, como Metaphor: ReFantazio o Final Fantasy VII Remake, ya no se quedan sin arrancar por falta de Visual C++. Panel de Control usa el que ya instaló Steam y, si no está, lo instala con el instalador del propio Steam.
* En 007 First Light te decimos qué opción elegir en el menú del juego para que el escalado funcione. Además, el registro de OptiScaler ya no crece hasta ocupar varios gigas.
* En equipos ARM, Lossless Scaling ya no te ofrece cambiar a la rama beta, porque ahí no funciona.

### English

* Upscalers now mark with a star the mode and model we tested for each game on your device, and pick them for you. If the game needs a change in its own graphics menu, you'll see it right above Activate.
* Mako 5.5 is here, with a new frame generation model that leaves less ghosting around fast moving edges. If you already had Mako 5, it updates by itself. Games also take less time to start the first time.
* The picker, the game list and the in-game notice tell you which Mako version you have installed.
* Games with Luma, such as Metaphor: ReFantazio or Final Fantasy VII Remake, no longer fail to start because Visual C++ is missing. Panel de Control uses the one Steam already installed and, if it isn't there, installs it with Steam's own installer.
* In 007 First Light we tell you which option to pick in the game's menu so upscaling works. The OptiScaler log also no longer grows to several gigabytes.
* On ARM devices, Lossless Scaling no longer offers to switch to the beta branch, since it doesn't work there.

### Italiano

* Gli upscaler segnano con una stella la modalità e il modello che abbiamo provato per ogni gioco sul tuo dispositivo, e li scelgono già per te. Se il gioco richiede una modifica nel suo menu grafico, la vedi subito sopra Attiva.
* Arriva Mako 5.5, con un nuovo modello di generazione dei frame che lascia meno ghosting sui bordi di ciò che si muove veloce. Se avevi già Mako 5, si aggiorna da solo. Inoltre i giochi si avviano più in fretta la prima volta.
* Il selettore, l'elenco dei giochi e l'avviso in gioco ti dicono quale versione di Mako hai installato.
* I giochi con Luma, come Metaphor: ReFantazio o Final Fantasy VII Remake, non restano più senza avviarsi per la mancanza di Visual C++. Panel de Control usa quello già installato da Steam e, se non c'è, lo installa con il programma di installazione di Steam.
* In 007 First Light ti diciamo quale opzione scegliere nel menu del gioco perché l'upscaling funzioni. Inoltre il log di OptiScaler non cresce più fino a occupare diversi gigabyte.
* Sui dispositivi ARM, Lossless Scaling non ti propone più di passare al ramo beta, perché lì non funziona.

### Deutsch

* Die Upscaler markieren mit einem Stern den Modus und das Modell, die wir für jedes Spiel auf deinem Gerät getestet haben, und wählen sie gleich für dich aus. Braucht das Spiel eine Änderung im eigenen Grafikmenü, siehst du das direkt über Aktivieren.
* Mako 5.5 ist da, mit einem neuen Modell zur Frame-Generierung, das an schnell bewegten Kanten weniger Ghosting hinterlässt. Wenn du Mako 5 schon hattest, aktualisiert es sich von selbst. Außerdem starten Spiele beim ersten Mal schneller.
* Auswahl, Spieleliste und Hinweis im Spiel zeigen dir, welche Mako-Version installiert ist.
* Spiele mit Luma wie Metaphor: ReFantazio oder Final Fantasy VII Remake starten wieder, auch wenn Visual C++ fehlte. Panel de Control nutzt die Version, die Steam schon installiert hat, und installiert sie sonst mit dem Installer von Steam.
* In 007 First Light sagen wir dir, welche Option du im Spielmenü wählen musst, damit das Upscaling greift. Außerdem wächst das OptiScaler-Protokoll nicht mehr auf mehrere Gigabyte an.
* Auf ARM-Geräten bietet Lossless Scaling keinen Wechsel mehr zum Beta-Zweig an, weil er dort nicht funktioniert.

### Português (Brasil)

* Os upscalers marcam com uma estrela o modo e o modelo que testamos em cada jogo no seu aparelho, e já vêm selecionados. Se o jogo precisar de um ajuste no próprio menu gráfico, você vê isso logo acima de Ativar.
* Chegou o Mako 5.5, com um novo modelo de geração de quadros que deixa menos ghosting nas bordas do que se move rápido. Se você já tinha o Mako 5, ele se atualiza sozinho. Além disso, os jogos abrem mais rápido na primeira vez.
* O seletor, a lista de jogos e o aviso dentro do jogo mostram qual versão do Mako você tem instalada.
* Os jogos com Luma, como Metaphor: ReFantazio ou Final Fantasy VII Remake, não deixam mais de abrir por falta do Visual C++. O Panel de Control usa o que a Steam já instalou e, se não estiver lá, instala com o instalador da própria Steam.
* No 007 First Light, a gente diz qual opção escolher no menu do jogo para o upscaling funcionar. Além disso, o log do OptiScaler não cresce mais até ocupar vários gigabytes.
* Em aparelhos ARM, o Lossless Scaling não oferece mais a troca para o ramo beta, porque ele não funciona ali.

### Français

* Les upscalers marquent d'une étoile le mode et le modèle que nous avons testés pour chaque jeu sur votre appareil, et les choisissent pour vous. Si le jeu demande un réglage dans son propre menu graphique, vous le voyez juste au-dessus d'Activer.
* Mako 5.5 arrive, avec un nouveau modèle de génération d'images qui laisse moins de ghosting sur les bords de ce qui bouge vite. Si vous aviez déjà Mako 5, il se met à jour tout seul. Les jeux démarrent aussi plus vite la première fois.
* Le sélecteur, la liste des jeux et l'avis en jeu vous indiquent quelle version de Mako est installée.
* Les jeux avec Luma, comme Metaphor : ReFantazio ou Final Fantasy VII Remake, ne refusent plus de démarrer faute de Visual C++. Panel de Control utilise celui que Steam a déjà installé et, s'il n'est pas là, l'installe avec l'installateur de Steam.
* Dans 007 First Light, nous vous indiquons l'option à choisir dans le menu du jeu pour que l'upscaling fonctionne. Le journal d'OptiScaler ne grossit plus non plus jusqu'à occuper plusieurs gigaoctets.
* Sur les appareils ARM, Lossless Scaling ne propose plus de passer à la branche bêta, car elle n'y fonctionne pas.

## [0.100.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.99.0...panel-de-control-v0.100.0) (2026-11-30)


### Español

* Los temas y los launchers ya leen el modelo de tu máquina desde Panel de Control.

### English

* Themes and launchers now read your device's model from Panel de Control.

### Italiano

* I temi e i launcher ora leggono il modello del tuo dispositivo da Panel de Control.

### Deutsch

* Themes und Launcher lesen das Modell deines Geräts jetzt aus Panel de Control.

### Português (Brasil)

* Os temas e os launchers agora leem o modelo do seu aparelho pelo Panel de Control.

### Français

* Les thèmes et les launchers lisent maintenant le modèle de votre appareil depuis Panel de Control.

## [0.99.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.98.0...panel-de-control-v0.99.0) (2026-11-30)


### Español

* Ya puedes poner FSR 4 y XeSS en tus juegos de Steam desde el widget de la Game Bar en Windows, como en Linux. Eliges el juego y la versión (FSR 4.1.2 Lite o Completo, FSR 4.1.1, XeSS o HLX FSR 4) y Panel de Control descarga e instala lo que haga falta. Al quitarlo, la carpeta del juego queda como estaba. Es experimental y se activa en los ajustes del widget.
* Elden Ring, Warframe, Monster Hunter y otros juegos que necesitan algo más usan en Windows las mismas recetas que en Linux, con su ajuste o su opción de arranque. Si hay que cambiar algo en el menú del juego, Panel de Control te lo dice.
* Algunos juegos solo activan el escalador con un mod que hay que descargar a mano, como el de Elden Ring. Panel de Control te dice cuál necesitas y dónde conseguirlo, eliges el archivo descargado y lo instala y lo quita junto con el escalador. Si Windows Defender lo bloquea, te avisa y te lleva al Historial de protección.
* La calidad y la nitidez se cambian desde el widget sin reinstalar. Si el juego está abierto, se aplican la próxima vez que lo arranques.
* Después de jugar un rato, el botón Comprobar que funciona te dice si el escalador está activo o si falta elegirlo en los gráficos del juego.
* Mientras juegas en Windows, arriba de la pantalla ves qué escalador está activo y a qué resolución. Si FSR 4 no ha arrancado y el juego usa uno más antiguo, también te lo dice. Puedes verlo solo al empezar, siempre o nunca.
* El widget de Windows tiene tres estilos nuevos que se cambian en Temas. Cristal es translúcido y puedes elegir su color. Instrumento es oscuro, con tonos ámbar, como un panel de mandos. Editorial va en blanco y negro con un toque de lima.
* Al quitar un escalador también se borran los archivos que Luma y ReShade crean al jugar y las carpetas de los mods. Si un archivo está en uso y no se puede borrar, el resto se quita igual y no pierdes los archivos originales del juego.
* Si Panel de Control había cambiado algo en el juego, como poner Red Dead Redemption 2 en DirectX 12, lo deshace al quitar el escalador. También en Linux.
* Si el archivo de un mod tiene contraseña, Panel de Control te la pide solo para ese archivo y puedes volver atrás si te equivocas.

### English

* You can now add FSR 4 and XeSS to your Steam games from the Game Bar widget on Windows, like on Linux. Pick the game and the version (FSR 4.1.2 Lite or Full, FSR 4.1.1, XeSS or HLX FSR 4) and Panel de Control downloads and installs what's needed. When you remove it, the game folder is left as it was. It's experimental and you turn it on in the widget's settings.
* Elden Ring, Warframe, Monster Hunter and other games that need extra steps use the same recipes on Windows as on Linux, with their setting or launch option. If something needs changing in the game's menu, Panel de Control tells you.
* Some games only turn the upscaler on with a mod you have to download yourself, like Elden Ring's. Panel de Control tells you which one you need and where to get it, you pick the downloaded file and it's installed and removed together with the upscaler. If Windows Defender blocks it, you're told and taken to Protection history.
* Quality and sharpness change from the widget without reinstalling. If the game is open, they apply the next time you start it.
* After playing for a bit, the Check that it works button tells you whether the upscaler is active or still needs picking in the game's graphics menu.
* While you play on Windows, the top of the screen shows which upscaler is active and at what resolution. If FSR 4 didn't start and the game uses an older one, it tells you that too. Show it only at the start, always or never.
* The Windows widget has three new styles you switch in Themes. Glass is translucent and you can pick its colour. Instrument is dark with amber tones, like a control panel. Editorial is black and white with a touch of lime.
* Removing an upscaler also deletes the files Luma and ReShade create while you play and the folders mods set up. If a file is in use and can't be deleted, the rest still comes out and you don't lose the game's original files.
* If Panel de Control changed something in the game, like setting Red Dead Redemption 2 to DirectX 12, it undoes it when you remove the upscaler. On Linux too.
* If a mod's archive has a password, Panel de Control asks for it just for that file, and you can go back if you get it wrong.

### Italiano

* Ora puoi aggiungere FSR 4 e XeSS ai tuoi giochi Steam dal widget della Game Bar su Windows, come su Linux. Scegli il gioco e la versione (FSR 4.1.2 Lite o Completo, FSR 4.1.1, XeSS o HLX FSR 4) e Panel de Control scarica e installa quello che serve. Quando lo togli, la cartella del gioco resta com'era. È sperimentale e si attiva nelle impostazioni del widget.
* Elden Ring, Warframe, Monster Hunter e altri giochi che richiedono qualche passo in più usano su Windows le stesse ricette di Linux, con la loro impostazione o opzione di avvio. Se c'è da cambiare qualcosa nel menu del gioco, Panel de Control te lo dice.
* Alcuni giochi attivano l'upscaler solo con una mod da scaricare a mano, come quella di Elden Ring. Panel de Control ti dice quale serve e dove trovarla, scegli il file scaricato e viene installato e tolto insieme all'upscaler. Se Windows Defender lo blocca, te lo dice e ti porta alla Cronologia protezione.
* Qualità e nitidezza si cambiano dal widget senza reinstallare. Se il gioco è aperto, si applicano al prossimo avvio.
* Dopo aver giocato un po', il pulsante Verifica che funzioni ti dice se l'upscaler è attivo o se devi ancora sceglierlo nel menu grafico del gioco.
* Mentre giochi su Windows, in alto sullo schermo vedi quale upscaler è attivo e a che risoluzione. Se FSR 4 non è partito e il gioco ne usa uno più vecchio, te lo dice. Puoi vederlo solo all'inizio, sempre o mai.
* Il widget di Windows ha tre nuovi stili che si cambiano in Temi. Vetro è traslucido e puoi sceglierne il colore. Strumento è scuro, con toni ambra, come un pannello di comando. Editoriale è in bianco e nero con un tocco di lime.
* Quando togli un upscaler vengono eliminati anche i file che Luma e ReShade creano mentre giochi e le cartelle delle mod. Se un file è in uso e non si può eliminare, il resto viene tolto lo stesso e non perdi i file originali del gioco.
* Se Panel de Control aveva cambiato qualcosa nel gioco, come mettere Red Dead Redemption 2 in DirectX 12, lo annulla quando togli l'upscaler. Anche su Linux.
* Se l'archivio di una mod ha una password, Panel de Control la chiede solo per quel file e puoi tornare indietro se sbagli.

### Deutsch

* Du kannst deinen Steam Spielen jetzt unter Windows über das Game Bar Widget FSR 4 und XeSS hinzufügen, wie unter Linux. Spiel und Version auswählen (FSR 4.1.2 Lite oder Voll, FSR 4.1.1, XeSS oder HLX FSR 4), und Panel de Control lädt herunter und installiert, was nötig ist. Beim Entfernen bleibt der Spielordner wie vorher. Die Funktion ist experimentell und wird in den Einstellungen des Widgets eingeschaltet.
* Elden Ring, Warframe, Monster Hunter und andere Spiele, die mehr brauchen, nutzen unter Windows dieselben Rezepte wie unter Linux, mit ihrer Einstellung oder Startoption. Muss im Spielmenü etwas umgestellt werden, sagt dir Panel de Control Bescheid.
* Manche Spiele schalten den Upscaler nur mit einer Mod ein, die man selbst herunterladen muss, etwa bei Elden Ring. Panel de Control sagt dir, welche du brauchst und wo du sie bekommst. Du wählst die heruntergeladene Datei aus, und sie wird zusammen mit dem Upscaler installiert und entfernt. Blockiert Windows Defender sie, erfährst du es und landest im Schutzverlauf.
* Qualität und Schärfe änderst du im Widget ohne Neuinstallation. Läuft das Spiel gerade, gelten sie ab dem nächsten Start.
* Nach einer Weile Spielen sagt dir der Knopf Prüfen, ob es funktioniert, ob der Upscaler aktiv ist oder ob du ihn noch im Grafikmenü des Spiels auswählen musst.
* Beim Spielen unter Windows siehst du oben auf dem Bildschirm, welcher Upscaler aktiv ist und mit welcher Auflösung. Ist FSR 4 nicht gestartet und das Spiel nutzt einen älteren, zeigt es dir das auch. Du kannst es nur beim Start, immer oder nie anzeigen.
* Das Windows Widget hat drei neue Stile, die du unter Themes wechselst. Glas ist durchscheinend und du kannst seine Farbe wählen. Instrument ist dunkel mit Bernsteintönen, wie ein Bedienpult. Editorial ist schwarz und weiß mit einem Hauch Limette.
* Beim Entfernen eines Upscalers werden auch die Dateien gelöscht, die Luma und ReShade beim Spielen anlegen, und die Ordner von Mods. Ist eine Datei in Benutzung und lässt sich nicht löschen, wird der Rest trotzdem entfernt und du verlierst keine Originaldateien des Spiels.
* Hat Panel de Control etwas im Spiel geändert, etwa Red Dead Redemption 2 auf DirectX 12 gestellt, wird das beim Entfernen des Upscalers rückgängig gemacht. Auch unter Linux.
* Hat das Archiv einer Mod ein Passwort, fragt Panel de Control nur für diese Datei danach, und du kannst zurückgehen, wenn du dich vertippst.

### Português (Brasil)

* Agora dá para colocar FSR 4 e XeSS nos seus jogos da Steam pelo widget da Game Bar no Windows, como no Linux. Você escolhe o jogo e a versão (FSR 4.1.2 Lite ou Completo, FSR 4.1.1, XeSS ou HLX FSR 4) e o Panel de Control baixa e instala o que for preciso. Ao remover, a pasta do jogo fica como estava. É experimental e se ativa nas configurações do widget.
* Elden Ring, Warframe, Monster Hunter e outros jogos que precisam de algo a mais usam no Windows as mesmas receitas do Linux, com a configuração ou o parâmetro de inicialização de cada um. Se for preciso mudar algo no menu do jogo, o Panel de Control avisa.
* Alguns jogos só ativam o upscaler com um mod que precisa ser baixado à mão, como o do Elden Ring. O Panel de Control diz qual você precisa e onde conseguir, você escolhe o arquivo baixado e ele é instalado e removido junto com o upscaler. Se o Windows Defender bloquear, você fica sabendo e vai direto para o Histórico de proteção.
* A qualidade e a nitidez mudam pelo widget sem reinstalar. Se o jogo estiver aberto, valem a partir da próxima vez que você abrir.
* Depois de jogar um pouco, o botão Verificar se funciona diz se o upscaler está ativo ou se ainda falta escolhê-lo no menu de gráficos do jogo.
* Enquanto você joga no Windows, o topo da tela mostra qual upscaler está ativo e em qual resolução. Se o FSR 4 não iniciou e o jogo usa um mais antigo, ele também avisa. Dá para ver só no começo, sempre ou nunca.
* O widget do Windows tem três estilos novos que você troca em Temas. Vidro é translúcido e você escolhe a cor. Instrumento é escuro, com tons de âmbar, como um painel de controle. Editorial é preto e branco com um toque de verde limão.
* Ao remover um upscaler, os arquivos que o Luma e o ReShade criam enquanto você joga e as pastas dos mods também são apagados. Se um arquivo estiver em uso e não puder ser apagado, o resto sai do mesmo jeito e você não perde os arquivos originais do jogo.
* Se o Panel de Control mudou algo no jogo, como colocar o Red Dead Redemption 2 em DirectX 12, ele desfaz isso ao remover o upscaler. No Linux também.
* Se o arquivo de um mod tiver senha, o Panel de Control pede a senha só para esse arquivo e você pode voltar se errar.

### Français

* Vous pouvez maintenant ajouter FSR 4 et XeSS à vos jeux Steam depuis le widget de la Game Bar sous Windows, comme sous Linux. Choisissez le jeu et la version (FSR 4.1.2 Lite ou Complet, FSR 4.1.1, XeSS ou HLX FSR 4) et Panel de Control télécharge et installe ce qu'il faut. Quand vous le retirez, le dossier du jeu reste comme avant. C'est expérimental et ça s'active dans les réglages du widget.
* Elden Ring, Warframe, Monster Hunter et d'autres jeux qui demandent un peu plus utilisent sous Windows les mêmes recettes que sous Linux, avec leur réglage ou leur option de lancement. S'il faut changer quelque chose dans le menu du jeu, Panel de Control vous le dit.
* Certains jeux n'activent l'upscaler qu'avec un mod à télécharger soi-même, comme celui d'Elden Ring. Panel de Control vous dit lequel il faut et où le trouver, vous choisissez le fichier téléchargé et il est installé et retiré avec l'upscaler. Si Windows Defender le bloque, vous êtes prévenu et envoyé vers l'Historique de protection.
* La qualité et la netteté se changent depuis le widget sans réinstaller. Si le jeu est ouvert, elles s'appliquent au prochain lancement.
* Après quelques minutes de jeu, le bouton Vérifier que ça marche vous dit si l'upscaler est actif ou s'il faut encore le choisir dans le menu graphique du jeu.
* Pendant que vous jouez sous Windows, le haut de l'écran indique quel upscaler est actif et à quelle résolution. Si FSR 4 n'a pas démarré et que le jeu en utilise un plus ancien, il vous le dit aussi. Affichez-le seulement au début, toujours ou jamais.
* Le widget Windows a trois nouveaux styles qui se changent dans Thèmes. Verre est translucide et vous choisissez sa couleur. Instrument est sombre, aux tons ambre, comme un tableau de bord. Éditorial est en noir et blanc avec une touche de vert citron.
* Quand vous retirez un upscaler, les fichiers que Luma et ReShade créent pendant le jeu et les dossiers des mods sont aussi supprimés. Si un fichier est utilisé et ne peut pas être supprimé, le reste est quand même retiré et vous ne perdez pas les fichiers d'origine du jeu.
* Si Panel de Control avait changé quelque chose dans le jeu, comme passer Red Dead Redemption 2 en DirectX 12, il l'annule quand vous retirez l'upscaler. Sous Linux aussi.
* Si l'archive d'un mod a un mot de passe, Panel de Control le demande seulement pour ce fichier, et vous pouvez revenir en arrière si vous vous trompez.

## [0.98.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.97.0...panel-de-control-v0.98.0) (2026-11-29)


### Español

* **TDP en la AYANEO FLIP 1S DS.** Panel de Control añade soporte experimental en Linux. Puedes ajustar el TDP hasta 25 W tanto con batería como con cargador. El control de TDP viene activado en instalaciones nuevas. Si ya lo habías desactivado, seguirá así al actualizar.
* **Hilos de CPU y ventilador.** En esta consola, abrir Panel de Control ya no reactiva los hilos de CPU que habías desactivado. Puedes consultar las RPM del ventilador si el sistema las muestra. El sistema o las herramientas que ya usas siguen controlando la GPU y el ventilador.

### English

* **TDP on the AYANEO FLIP 1S DS.** Panel de Control adds experimental Linux support. You can set the TDP up to 25 W on battery or while plugged in. TDP control starts enabled on a fresh install. If you previously turned it off, it stays off after the update.
* **CPU threads and fan speed.** On this handheld, opening Panel de Control keeps disabled CPU threads offline. You can check the fan speed in RPM when the system reports it. The system or your existing tools continue to control the GPU and fan.

### Italiano

* **TDP su AYANEO FLIP 1S DS.** Panel de Control introduce il supporto sperimentale su Linux. Puoi impostare il TDP fino a 25 W sia a batteria sia con il caricatore collegato. Nelle nuove installazioni il controllo del TDP è attivo. Se lo avevi disattivato, rimane disattivato dopo l’aggiornamento.
* **Thread della CPU e velocità della ventola.** Su questa console, quando apri Panel de Control i thread della CPU che avevi disattivato restano tali. Puoi vedere i giri al minuto della ventola se il sistema li rileva. La GPU e la ventola restano sotto il controllo del sistema o degli strumenti che già usi.

### Deutsch

* **TDP auf dem AYANEO FLIP 1S DS.** Panel de Control unterstützt das Gerät unter Linux jetzt experimentell. Du kannst die TDP im Akku- und Netzbetrieb auf bis zu 25 W einstellen. Bei einer Neuinstallation ist die TDP-Steuerung eingeschaltet. Hattest du sie ausgeschaltet, bleibt sie nach dem Update aus.
* **CPU-Threads und Lüfterdrehzahl.** Auf diesem Handheld bleiben deaktivierte CPU-Threads beim Öffnen von Panel de Control ausgeschaltet. Du kannst die Lüfterdrehzahl in Umdrehungen pro Minute ablesen, wenn das System sie meldet. Die Steuerung von GPU und Lüfter übernehmen weiterhin das System oder deine bisherigen Tools.

### Português (Brasil)

* **TDP no AYANEO FLIP 1S DS.** O Panel de Control ganhou suporte experimental ao aparelho no Linux. Você pode ajustar o TDP até 25 W tanto na bateria quanto com o carregador conectado. O controle de TDP vem ativado em instalações novas. Se você já o desativou, ele continua desativado após a atualização.
* **Threads da CPU e velocidade da ventoinha.** Nesse aparelho, abrir o Panel de Control mantém desativadas as threads da CPU que você desligou. Você pode ver a rotação da ventoinha em RPM quando o sistema informa esse valor. O sistema ou as ferramentas que você já usa continuam controlando a GPU e a ventoinha.

### Français

* **TDP sur l’AYANEO FLIP 1S DS.** Panel de Control propose une prise en charge expérimentale sous Linux. Vous pouvez régler le TDP jusqu’à 25 W sur batterie comme sur secteur. Le contrôle du TDP est activé à la première installation. Si vous l’aviez désactivé, il le reste après la mise à jour.
* **Threads du processeur et vitesse du ventilateur.** Sur cette console, les threads du processeur que vous aviez désactivés restent désactivés à l’ouverture de Panel de Control. Vous pouvez consulter la vitesse du ventilateur en tours par minute si le système la fournit. Le système ou vos outils habituels gardent le contrôle du GPU et du ventilateur.

## [0.97.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.96.0...panel-de-control-v0.97.0) (2026-11-26)


### Español

* **FSR 4 en Diablo IV:** Si tu gráfica lo admite, Panel de Control usa el FSR 4 de Proton, que no toca los archivos del juego. En el resto, instala una versión de OptiScaler que el juego acepta, porque con otras se cerraba a los pocos minutos de entrar en partida.
* **Juegos que se cierran con mods:** En los juegos con antitrampas que cierran al detectar programas no firmados, Panel de Control recomienda ahora una versión que el juego acepta. Si un escalador hace que un juego se cierre nada más arrancar, la próxima vez te recomienda otro. Puedes seguir instalando el que quieras.
* **FSR 4 con las versiones nuevas de OptiScaler:** Con OptiScaler 0.9.5 o posterior, FSR 4 podía acabar funcionando como FSR 3 sin avisar. Ya se configura bien.
* **Gráficas RX 9060 y RX 9070 junto a una gráfica integrada:** Panel de Control ya reconoce la gráfica dedicada y ofrece FSR 4 en su versión completa.
* **FSR 4.1.2 Lite al día:** Las DLL de FSR 4.1.2 Lite se actualizan a su última versión. En gráficas dedicadas RX 7000 hay dos variantes: una idéntica a la de AMD y otra más rápida que no da exactamente la misma imagen.
* **Atajos de otras tiendas:** Los juegos de otras tiendas en los que no se puede instalar un escalador ya aparecen en la lista con el motivo, en vez de desaparecer. Los atajos con algún dato repetido ya no impiden encontrar el resto.
* **God of War Ragnarök:** Panel de Control ya no recomienda HelixSR en este juego, porque hacía desaparecer FSR de su menú de gráficos.
* **Etiqueta del escalador en más temas:** Los temas que dibujan las portadas a su manera ya pueden mostrar qué escalador tiene cada juego.
* **Lossless Scaling en consolas ARM:** Si ya tienes instalada la versión para ARM, Panel de Control la usa y configura cada juego, en vez de descargar una que no funciona ahí.

### English

* **FSR 4 in Diablo IV:** If your graphics card supports it, Panel de Control uses Proton's FSR 4, which doesn't touch the game's files. Otherwise it installs a version of OptiScaler the game accepts, because with other versions it closed a few minutes into a match.
* **Games that close with mods:** In games with anti-cheat that close when they spot unsigned software, Panel de Control now recommends a version the game accepts. If an upscaler makes a game close right after it starts, it recommends a different one next time. You can still install whichever you want.
* **FSR 4 with newer OptiScaler versions:** With OptiScaler 0.9.5 or later, FSR 4 could quietly end up running as FSR 3. It's now set up correctly.
* **RX 9060 and RX 9070 cards next to integrated graphics:** Panel de Control now recognises the dedicated card and offers the full version of FSR 4.
* **FSR 4.1.2 Lite up to date:** The FSR 4.1.2 Lite DLLs are updated to their latest version. Dedicated RX 7000 cards get two variants: one identical to AMD's and a faster one that doesn't give exactly the same image.
* **Shortcuts from other stores:** Games from other stores where an upscaler can't be installed now show up in the list with the reason instead of disappearing. Shortcuts with a repeated field no longer stop the rest from being found.
* **God of War Ragnarök:** Panel de Control no longer recommends HelixSR in this game, because it made FSR disappear from its graphics menu.
* **Upscaler label in more themes:** Themes that draw covers their own way can now show which upscaler each game has.
* **Lossless Scaling on ARM consoles:** If you already have the ARM version installed, Panel de Control uses it and sets up each game, instead of downloading one that doesn't work there.

### Italiano

* **FSR 4 in Diablo IV:** Se la tua scheda video lo supporta, Panel de Control usa l'FSR 4 di Proton, che non tocca i file del gioco. Altrimenti installa una versione di OptiScaler che il gioco accetta, perché con le altre si chiudeva dopo pochi minuti di partita.
* **Giochi che si chiudono con le mod:** Nei giochi con anticheat che si chiudono quando trovano programmi non firmati, Panel de Control ora consiglia una versione che il gioco accetta. Se un upscaler fa chiudere un gioco appena avviato, la volta dopo te ne consiglia un altro. Puoi comunque installare quello che vuoi.
* **FSR 4 con le versioni nuove di OptiScaler:** Con OptiScaler 0.9.5 o successivo, FSR 4 poteva finire a funzionare come FSR 3 senza avvisare. Ora viene configurato bene.
* **Schede RX 9060 e RX 9070 insieme a una grafica integrata:** Panel de Control ora riconosce la scheda dedicata e offre FSR 4 nella versione completa.
* **FSR 4.1.2 Lite aggiornato:** Le DLL di FSR 4.1.2 Lite passano all'ultima versione. Sulle schede dedicate RX 7000 ci sono due varianti: una identica a quella di AMD e una più veloce che non dà esattamente la stessa immagine.
* **Scorciatoie di altri store:** I giochi di altri store dove non si può installare un upscaler ora compaiono nella lista con il motivo, invece di sparire. Le scorciatoie con un dato ripetuto non impediscono più di trovare le altre.
* **God of War Ragnarök:** Panel de Control non consiglia più HelixSR in questo gioco, perché faceva sparire FSR dal suo menu grafico.
* **Etichetta dell'upscaler in più temi:** I temi che disegnano le copertine a modo loro ora possono mostrare quale upscaler ha ogni gioco.
* **Lossless Scaling sulle console ARM:** Se hai già installato la versione per ARM, Panel de Control la usa e configura ogni gioco, invece di scaricarne una che lì non funziona.

### Deutsch

* **FSR 4 in Diablo IV:** Wenn deine Grafikkarte es unterstützt, nutzt Panel de Control das FSR 4 von Proton, das die Spieldateien nicht anfasst. Sonst installiert es eine OptiScaler-Version, die das Spiel akzeptiert, denn mit anderen schloss es sich nach ein paar Minuten im Spiel.
* **Spiele, die sich bei Mods schließen:** In Spielen mit Anti-Cheat, die sich bei nicht signierter Software schließen, empfiehlt Panel de Control jetzt eine Version, die das Spiel akzeptiert. Wenn ein Upscaler ein Spiel direkt nach dem Start schließt, empfiehlt es beim nächsten Mal einen anderen. Du kannst trotzdem installieren, was du willst.
* **FSR 4 mit neueren OptiScaler-Versionen:** Mit OptiScaler 0.9.5 oder neuer konnte FSR 4 unbemerkt als FSR 3 laufen. Das wird jetzt richtig eingestellt.
* **RX 9060 und RX 9070 neben integrierter Grafik:** Panel de Control erkennt jetzt die dedizierte Karte und bietet die volle Version von FSR 4 an.
* **FSR 4.1.2 Lite aktuell:** Die DLLs von FSR 4.1.2 Lite sind auf dem neuesten Stand. Dedizierte RX-7000-Karten bekommen zwei Varianten: eine, die mit der von AMD identisch ist, und eine schnellere, die nicht ganz dasselbe Bild liefert.
* **Verknüpfungen aus anderen Stores:** Spiele aus anderen Stores, in denen sich kein Upscaler installieren lässt, erscheinen jetzt mit dem Grund in der Liste, statt zu verschwinden. Verknüpfungen mit einem doppelten Eintrag verhindern nicht mehr, dass die anderen gefunden werden.
* **God of War Ragnarök:** Panel de Control empfiehlt in diesem Spiel kein HelixSR mehr, weil damit FSR aus dem Grafikmenü verschwand.
* **Upscaler-Hinweis in mehr Themes:** Themes, die Cover auf ihre eigene Art zeichnen, können jetzt zeigen, welchen Upscaler jedes Spiel hat.
* **Lossless Scaling auf ARM-Konsolen:** Wenn du die ARM-Version schon installiert hast, nutzt Panel de Control sie und richtet jedes Spiel ein, statt eine herunterzuladen, die dort nicht läuft.

### Português (Brasil)

* **FSR 4 no Diablo IV:** Se a sua placa de vídeo suporta, o Panel de Control usa o FSR 4 do Proton, que não mexe nos arquivos do jogo. Nos outros casos, instala uma versão do OptiScaler que o jogo aceita, porque com outras ele fechava poucos minutos depois de entrar na partida.
* **Jogos que fecham com mods:** Em jogos com anticheat que fecham ao detectar programas sem assinatura, o Panel de Control agora recomenda uma versão que o jogo aceita. Se um upscaler faz um jogo fechar logo depois de abrir, na próxima vez ele recomenda outro. Você continua podendo instalar o que quiser.
* **FSR 4 com as versões novas do OptiScaler:** Com o OptiScaler 0.9.5 ou mais novo, o FSR 4 podia acabar funcionando como FSR 3 sem avisar. Agora ele é configurado direito.
* **Placas RX 9060 e RX 9070 junto com gráfico integrado:** O Panel de Control agora reconhece a placa dedicada e oferece o FSR 4 na versão completa.
* **FSR 4.1.2 Lite atualizado:** As DLLs do FSR 4.1.2 Lite foram atualizadas para a versão mais recente. Nas placas dedicadas RX 7000 há duas variantes: uma idêntica à da AMD e outra mais rápida que não dá exatamente a mesma imagem.
* **Atalhos de outras lojas:** Jogos de outras lojas em que não dá para instalar um upscaler agora aparecem na lista com o motivo, em vez de sumir. Atalhos com algum dado repetido não impedem mais que os outros sejam encontrados.
* **God of War Ragnarök:** O Panel de Control não recomenda mais o HelixSR neste jogo, porque ele fazia o FSR sumir do menu de gráficos.
* **Etiqueta do upscaler em mais temas:** Temas que desenham as capas do seu próprio jeito agora podem mostrar qual upscaler cada jogo tem.
* **Lossless Scaling em consoles ARM:** Se você já tem a versão para ARM instalada, o Panel de Control usa ela e configura cada jogo, em vez de baixar uma que não funciona ali.

### Français

* **FSR 4 dans Diablo IV :** Si votre carte graphique le permet, Panel de Control utilise le FSR 4 de Proton, qui ne touche pas aux fichiers du jeu. Sinon, il installe une version d'OptiScaler que le jeu accepte, car avec les autres il se fermait au bout de quelques minutes de partie.
* **Jeux qui se ferment avec des mods :** Dans les jeux avec anti-triche qui se ferment quand ils repèrent un programme non signé, Panel de Control recommande maintenant une version que le jeu accepte. Si un upscaler fait fermer un jeu juste après son lancement, il en recommande un autre la fois suivante. Vous pouvez toujours installer celui que vous voulez.
* **FSR 4 avec les nouvelles versions d'OptiScaler :** Avec OptiScaler 0.9.5 ou plus récent, FSR 4 pouvait finir par tourner comme FSR 3 sans prévenir. Il est maintenant bien configuré.
* **Cartes RX 9060 et RX 9070 avec une puce graphique intégrée :** Panel de Control reconnaît maintenant la carte dédiée et propose FSR 4 dans sa version complète.
* **FSR 4.1.2 Lite à jour :** Les DLL de FSR 4.1.2 Lite passent à leur dernière version. Les cartes dédiées RX 7000 ont deux variantes : une identique à celle d'AMD et une plus rapide qui ne donne pas exactement la même image.
* **Raccourcis d'autres boutiques :** Les jeux d'autres boutiques où l'on ne peut pas installer d'upscaler apparaissent maintenant dans la liste avec la raison, au lieu de disparaître. Les raccourcis avec une donnée en double n'empêchent plus de trouver les autres.
* **God of War Ragnarök :** Panel de Control ne recommande plus HelixSR dans ce jeu, car il faisait disparaître FSR de son menu graphique.
* **Étiquette de l'upscaler dans plus de thèmes :** Les thèmes qui dessinent les jaquettes à leur façon peuvent maintenant afficher l'upscaler de chaque jeu.
* **Lossless Scaling sur les consoles ARM :** Si vous avez déjà installé la version pour ARM, Panel de Control l'utilise et configure chaque jeu, au lieu d'en télécharger une qui n'y fonctionne pas.

## [0.96.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.95.1...panel-de-control-v0.96.0) (2026-11-25)


### Español

* **La pantalla JSAUX PIXEL de la Steam Machine, desde Panel de Control:** En Accesorios eliges qué muestra el panel LED: relojes, el tiempo de tu ciudad, el rendimiento del equipo, animaciones o una mascota que vive contigo. También ajustas el brillo, lo apagas, programas un horario de noche y decides qué hace al suspender. Si la app de JSAUX está usando el panel, un botón te lo devuelve.
* **Cambia solo cuando juegas:** Puedes elegir qué se ve durante una partida, como la portada del juego, el tiempo de sesión, los FPS o un cronómetro de speedrun, y al salir vuelve tu escena. Los logros aparecen un momento en el panel.
* **Dibuja y monta tus propias pantallas:** Hay un editor de dibujo con fotogramas para animar y otro para combinar reloj, métricas, texto, pegatinas y tus dibujos. Los dos se manejan bien con el mando y tienen deshacer. También puedes importar una imagen o un GIF.
* **El panel se cuida solo:** Solo se escribe en la pantalla cuando de verdad cambia algo, para no desgastarla. Los textos del panel salen en el idioma de Panel de Control.

### English

* **The Steam Machine's JSAUX PIXEL display, from Panel de Control:** In Accessories you pick what the LED panel shows: clocks, the weather in your city, how your system is running, animations or a pet that lives with you. You can also set the brightness, turn it off, schedule a night window and choose what it does when the system sleeps. If the JSAUX app is using the panel, one button hands it back.
* **It switches on its own when you play:** You can choose what shows during a game, like the game's cover, session time, FPS or a speedrun timer, and your scene comes back when you quit. Achievements pop up on the panel for a moment.
* **Draw and build your own screens:** There is a drawing editor with frames to animate and another one to combine clocks, stats, text, stickers and your drawings. Both work well with a controller and have undo. You can also import an image or a GIF.
* **The panel looks after itself:** The display is only written when something really changes, so it doesn't wear out. Text on the panel follows Panel de Control's language.

### Italiano

* **Il display JSAUX PIXEL della Steam Machine, da Panel de Control:** In Accessori scegli cosa mostra il pannello LED: orologi, il meteo della tua città, le prestazioni del sistema, animazioni o un animaletto che vive con te. Puoi anche regolare la luminosità, spegnerlo, programmare una fascia notturna e scegliere cosa fa quando il sistema va in sospensione. Se l'app di JSAUX sta usando il pannello, un pulsante te lo restituisce.
* **Cambia da solo quando giochi:** Puoi scegliere cosa si vede durante una partita, come la copertina del gioco, il tempo di sessione, gli FPS o un cronometro da speedrun, e quando esci torna la tua scena. Gli obiettivi compaiono per un momento sul pannello.
* **Disegna e componi le tue schermate:** C'è un editor di disegno con fotogrammi per animare e un altro per combinare orologio, statistiche, testo, adesivi e i tuoi disegni. Entrambi si usano bene con il controller e hanno l'annulla. Puoi anche importare un'immagine o una GIF.
* **Il pannello si protegge da solo:** Il display viene scritto solo quando cambia davvero qualcosa, così non si consuma. I testi sul pannello seguono la lingua di Panel de Control.

### Deutsch

* **Das JSAUX-PIXEL-Display der Steam Machine, direkt aus Panel de Control:** Unter Zubehör wählst du, was das LED-Panel zeigt: Uhren, das Wetter in deiner Stadt, die Leistung deines Systems, Animationen oder ein Haustier, das bei dir wohnt. Du kannst auch die Helligkeit einstellen, es ausschalten, eine Nachtzeit planen und festlegen, was im Standby passiert. Wenn die JSAUX-App das Panel benutzt, holst du es dir mit einem Knopf zurück.
* **Es wechselt von selbst, wenn du spielst:** Du kannst wählen, was während eines Spiels zu sehen ist, etwa das Cover, die Sitzungszeit, die FPS oder ein Speedrun-Timer, und beim Beenden kommt deine Szene zurück. Erfolge erscheinen kurz auf dem Panel.
* **Zeichne und baue deine eigenen Anzeigen:** Es gibt einen Zeicheneditor mit Einzelbildern zum Animieren und einen zweiten, um Uhr, Werte, Text, Sticker und deine Zeichnungen zu kombinieren. Beide lassen sich gut mit dem Controller bedienen und haben Rückgängig. Du kannst auch ein Bild oder ein GIF importieren.
* **Das Panel schont sich selbst:** Auf das Display wird nur geschrieben, wenn sich wirklich etwas ändert, damit es sich nicht abnutzt. Texte auf dem Panel folgen der Sprache von Panel de Control.

### Português (Brasil)

* **A tela JSAUX PIXEL do Steam Machine, pelo Panel de Control:** Em Acessórios você escolhe o que o painel de LED mostra: relógios, o clima da sua cidade, o desempenho do sistema, animações ou um bichinho que vive com você. Também dá para ajustar o brilho, desligar, programar um horário noturno e escolher o que acontece quando o sistema entra em suspensão. Se o app da JSAUX estiver usando o painel, um botão devolve o controle para você.
* **Muda sozinho quando você joga:** Você pode escolher o que aparece durante uma partida, como a capa do jogo, o tempo de sessão, os FPS ou um cronômetro de speedrun, e ao sair sua cena volta. As conquistas aparecem por um momento no painel.
* **Desenhe e monte suas próprias telas:** Tem um editor de desenho com quadros para animar e outro para juntar relógio, métricas, texto, adesivos e seus desenhos. Os dois funcionam bem com o controle e têm desfazer. Você também pode importar uma imagem ou um GIF.
* **O painel se cuida sozinho:** A tela só é gravada quando algo muda de verdade, para não se desgastar. Os textos do painel seguem o idioma do Panel de Control.

### Français

* **L'écran JSAUX PIXEL de la Steam Machine, depuis Panel de Control :** Dans Accessoires, vous choisissez ce qu'affiche le panneau LED : horloges, la météo de votre ville, les performances du système, des animations ou un petit compagnon qui vit avec vous. Vous pouvez aussi régler la luminosité, l'éteindre, programmer une plage de nuit et choisir ce qu'il fait quand le système se met en veille. Si l'application JSAUX utilise le panneau, un bouton vous le rend.
* **Il change tout seul quand vous jouez :** Vous pouvez choisir ce qui s'affiche pendant une partie, comme la jaquette du jeu, le temps de session, les FPS ou un chrono de speedrun, et votre scène revient quand vous quittez. Les succès s'affichent un instant sur le panneau.
* **Dessinez et composez vos propres écrans :** Il y a un éditeur de dessin avec des images pour animer et un autre pour assembler horloge, statistiques, texte, autocollants et vos dessins. Les deux se pilotent bien à la manette et permettent d'annuler. Vous pouvez aussi importer une image ou un GIF.
* **Le panneau se ménage tout seul :** L'écran n'est réécrit que quand quelque chose change vraiment, pour ne pas l'user. Les textes du panneau suivent la langue de Panel de Control.

## [0.95.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.95.0...panel-de-control-v0.95.1) (2026-11-24)


### Español

* **Monster Hunter Rise ya funciona con Escaladores:** OptiScaler se cargaba pero el juego nunca ofrecía DLSS, así que no escalaba nada. Ahora se instala como pide la guía de OptiScaler para este juego, con REFramework incluido, y en sus opciones gráficas aparece DLSS para elegirlo.
* **Más juegos reciben el archivo que necesitan:** Cuando la guía de OptiScaler pide instalarlo con otro nombre de archivo, Panel de Control ahora le hace caso en todos los juegos. Antes lo ignoraba en casi todos y juegos como INDIKA, Persona 3 Reload o la trilogía de GTA podían cargar el escalador sin que hiciera nada.
* **God of War Ragnarök ya no se rompe con el modo DLL:** Cambiar su librería de FSR hacía que el juego mostrara un error al arrancar. Ahora ese modo no se ofrece en este juego y se usa OptiScaler, que sí funciona.
* **Activar un tema ya no lo desactiva al momento:** Al pulsar Activar tema, el botón pasaba a Desactivar tema y una segunda pulsación lo apagaba antes de verlo. Ahora muestra Tema activado unos segundos y no hace caso a esa segunda pulsación.
* **Tus propios temas ya no salen como un problema:** La comprobación de temas marcaba los temas de CSS Loader que tú usas aunque no tuvieras activo ninguno de los nuestros, y Solucionar los apagaba. Ahora solo los señala si chocan con un tema nuestro activo.
* **Los fondos de los juegos se ven en más juegos:** En los temas que pintan su propio fondo, algunos juegos y los accesos directos que no son de Steam se quedaban sin imagen. Ahora se usa la imagen real del juego, también la que hayas puesto tú.
* **Eliges qué suena al seleccionar un juego:** En Ambiente puedes decidir si suena la banda sonora de Apple Music, el audio del tráiler, uno primero y el otro si no hay, o dejarlo como estaba.
* **El TDP de la MSI Claw A8 con SteamOS vuelve a subir:** Se quedaba en unos 20 W aunque eligieras más. Ahora el límite que pones se aplica de verdad.

### English

* **Monster Hunter Rise now works with Upscalers:** OptiScaler loaded but the game never offered DLSS, so nothing was upscaled. It now installs the way the OptiScaler guide asks for this game, REFramework included, and DLSS shows up in its graphics options to pick.
* **More games get the file they need:** When the OptiScaler guide asks for it to be installed under a different file name, Panel de Control now follows it in every game. Before, it ignored it in almost all of them, and games like INDIKA, Persona 3 Reload or the GTA trilogy could load the upscaler without it doing anything.
* **God of War Ragnarök no longer breaks with DLL mode:** Swapping its FSR library made the game show an error at start. That mode is no longer offered for this game and OptiScaler is used instead, which works.
* **Activating a theme no longer turns it off right away:** After pressing Activate theme, the button became Deactivate theme and a second press switched the theme off before you could see it. It now shows Theme activated for a few seconds and ignores that second press.
* **Your own themes no longer show up as a problem:** The theme check flagged the CSS Loader themes you use even with none of ours on, and Fix switched them off. It now only points them out when they clash with one of our themes that is on.
* **Game backgrounds show in more games:** In themes that draw their own background, some games and non-Steam shortcuts were left without an image. The game's real image is used now, including one you set yourself.
* **You choose what plays when you select a game:** In Ambient you can pick the Apple Music soundtrack, the trailer audio, one first and the other when there is none, or keep it as it was.
* **The MSI Claw A8 TDP on SteamOS goes up again:** It stayed around 20 W even when you picked more. The limit you set now really applies.

### Italiano

* **Monster Hunter Rise ora funziona con Upscaler:** OptiScaler si caricava ma il gioco non offriva mai DLSS, quindi non scalava nulla. Ora si installa come chiede la guida di OptiScaler per questo gioco, REFramework incluso, e nelle opzioni grafiche compare DLSS da scegliere.
* **Più giochi ricevono il file di cui hanno bisogno:** Quando la guida di OptiScaler chiede di installarlo con un altro nome di file, Panel de Control ora la segue in tutti i giochi. Prima la ignorava in quasi tutti, e giochi come INDIKA, Persona 3 Reload o la trilogia di GTA potevano caricare l'upscaler senza che facesse nulla.
* **God of War Ragnarök non si rompe più con la modalità DLL:** Cambiare la sua libreria FSR faceva comparire un errore all'avvio. Ora questa modalità non viene offerta per questo gioco e si usa OptiScaler, che funziona.
* **Attivare un tema non lo disattiva più subito:** Dopo aver premuto Attiva tema, il pulsante diventava Disattiva tema e una seconda pressione spegneva il tema prima di vederlo. Ora mostra Tema attivato per qualche secondo e ignora quella seconda pressione.
* **I tuoi temi non risultano più un problema:** Il controllo dei temi segnalava i temi di CSS Loader che usi anche senza nessuno dei nostri attivo, e Risolvi li spegneva. Ora li indica solo se si scontrano con un nostro tema attivo.
* **Gli sfondi dei giochi si vedono in più giochi:** Nei temi che disegnano il proprio sfondo, alcuni giochi e i collegamenti non Steam restavano senza immagine. Ora si usa l'immagine vera del gioco, anche quella che hai messo tu.
* **Scegli cosa suona quando selezioni un gioco:** In Atmosfera puoi scegliere la colonna sonora di Apple Music, l'audio del trailer, uno prima e l'altro se manca, oppure lasciarlo com'era.
* **Il TDP della MSI Claw A8 con SteamOS torna a salire:** Restava intorno ai 20 W anche se ne sceglievi di più. Ora il limite che imposti si applica davvero.

### Deutsch

* **Monster Hunter Rise funktioniert jetzt mit Upscaler:** OptiScaler wurde geladen, aber das Spiel bot nie DLSS an, also wurde nichts hochskaliert. Jetzt wird es so installiert, wie die OptiScaler-Anleitung es für dieses Spiel verlangt, mit REFramework, und in den Grafikoptionen erscheint DLSS zur Auswahl.
* **Mehr Spiele bekommen die Datei, die sie brauchen:** Wenn die OptiScaler-Anleitung einen anderen Dateinamen für die Installation verlangt, hält sich Panel de Control jetzt in jedem Spiel daran. Vorher wurde das fast überall ignoriert, und Spiele wie INDIKA, Persona 3 Reload oder die GTA-Trilogie konnten den Upscaler laden, ohne dass er etwas tat.
* **God of War Ragnarök geht mit dem DLL-Modus nicht mehr kaputt:** Das Austauschen seiner FSR-Bibliothek ließ das Spiel beim Start einen Fehler zeigen. Dieser Modus wird für das Spiel nicht mehr angeboten, stattdessen läuft OptiScaler, das funktioniert.
* **Ein Theme zu aktivieren schaltet es nicht mehr sofort aus:** Nach Theme aktivieren wurde der Knopf zu Theme deaktivieren, und ein zweiter Druck schaltete das Theme aus, bevor man es sah. Jetzt zeigt er ein paar Sekunden Theme aktiviert und ignoriert diesen zweiten Druck.
* **Deine eigenen Themes gelten nicht mehr als Problem:** Die Theme-Prüfung markierte deine CSS-Loader-Themes, auch wenn keins von unseren aktiv war, und Beheben schaltete sie aus. Jetzt weist sie nur darauf hin, wenn sie mit einem aktiven Theme von uns kollidieren.
* **Spielhintergründe erscheinen in mehr Spielen:** In Themes mit eigenem Hintergrund blieben manche Spiele und Nicht-Steam-Verknüpfungen ohne Bild. Jetzt wird das echte Bild des Spiels verwendet, auch eines, das du selbst gesetzt hast.
* **Du wählst, was beim Auswählen eines Spiels läuft:** In Ambiente kannst du den Soundtrack von Apple Music, den Trailer-Ton, eins zuerst und das andere, wenn es fehlt, wählen oder alles lassen, wie es war.
* **Die TDP der MSI Claw A8 unter SteamOS steigt wieder:** Sie blieb bei etwa 20 W, auch wenn du mehr eingestellt hast. Jetzt gilt das Limit, das du setzt, wirklich.

### Português (Brasil)

* **Monster Hunter Rise agora funciona com o Upscalers:** O OptiScaler carregava, mas o jogo nunca oferecia DLSS, então nada era escalado. Agora ele é instalado como o guia do OptiScaler pede para esse jogo, com o REFramework incluído, e o DLSS aparece nas opções gráficas para escolher.
* **Mais jogos recebem o arquivo de que precisam:** Quando o guia do OptiScaler pede para instalar com outro nome de arquivo, o Panel de Control agora segue isso em todos os jogos. Antes ele ignorava em quase todos, e jogos como INDIKA, Persona 3 Reload ou a trilogia GTA podiam carregar o upscaler sem que ele fizesse nada.
* **God of War Ragnarök não quebra mais com o modo DLL:** Trocar a biblioteca de FSR fazia o jogo mostrar um erro ao abrir. Agora esse modo não é oferecido nesse jogo e o OptiScaler é usado no lugar, que funciona.
* **Ativar um tema não o desativa mais na hora:** Depois de apertar Ativar tema, o botão virava Desativar tema e um segundo toque desligava o tema antes de você ver. Agora ele mostra Tema ativado por alguns segundos e ignora esse segundo toque.
* **Seus próprios temas não aparecem mais como problema:** A verificação de temas marcava os temas do CSS Loader que você usa mesmo sem nenhum dos nossos ativo, e Resolver os desligava. Agora só aponta quando eles batem com um tema nosso ativo.
* **Os fundos dos jogos aparecem em mais jogos:** Nos temas que desenham o próprio fundo, alguns jogos e atalhos que não são da Steam ficavam sem imagem. Agora é usada a imagem real do jogo, inclusive a que você mesmo colocou.
* **Você escolhe o que toca ao selecionar um jogo:** Em Ambiente você pode escolher a trilha do Apple Music, o áudio do trailer, um primeiro e o outro se não houver, ou deixar como estava.
* **O TDP do MSI Claw A8 no SteamOS volta a subir:** Ficava em uns 20 W mesmo escolhendo mais. Agora o limite que você define é aplicado de verdade.

### Français

* **Monster Hunter Rise fonctionne maintenant avec Upscalers :** OptiScaler se chargeait mais le jeu ne proposait jamais DLSS, donc rien n'était mis à l'échelle. Il s'installe maintenant comme le demande le guide d'OptiScaler pour ce jeu, REFramework compris, et DLSS apparaît dans ses options graphiques.
* **Plus de jeux reçoivent le fichier dont ils ont besoin :** Quand le guide d'OptiScaler demande de l'installer sous un autre nom de fichier, Panel de Control le suit maintenant dans tous les jeux. Avant, il l'ignorait presque partout, et des jeux comme INDIKA, Persona 3 Reload ou la trilogie GTA pouvaient charger l'upscaler sans qu'il fasse quoi que ce soit.
* **God of War Ragnarök ne casse plus avec le mode DLL :** Remplacer sa bibliothèque FSR faisait afficher une erreur au lancement. Ce mode n'est plus proposé pour ce jeu et OptiScaler est utilisé à la place, ce qui fonctionne.
* **Activer un thème ne le désactive plus aussitôt :** Après Activer le thème, le bouton devenait Désactiver le thème et un deuxième appui éteignait le thème avant qu'on le voie. Il affiche maintenant Thème activé quelques secondes et ignore ce deuxième appui.
* **Vos propres thèmes ne sont plus signalés comme un problème :** La vérification des thèmes signalait les thèmes CSS Loader que vous utilisez même sans aucun des nôtres actif, et Corriger les éteignait. Elle ne les signale maintenant que s'ils entrent en conflit avec l'un de nos thèmes actifs.
* **Les fonds des jeux s'affichent dans plus de jeux :** Dans les thèmes qui dessinent leur propre fond, certains jeux et les raccourcis hors Steam restaient sans image. La vraie image du jeu est maintenant utilisée, y compris celle que vous avez mise vous-même.
* **Vous choisissez ce qui joue quand vous sélectionnez un jeu :** Dans Ambiance, vous pouvez choisir la bande-son Apple Music, le son de la bande-annonce, l'un d'abord et l'autre s'il n'y en a pas, ou garder le réglage d'avant.
* **Le TDP du MSI Claw A8 sous SteamOS remonte :** Il restait vers 20 W même en choisissant plus. La limite que vous réglez s'applique maintenant vraiment.

## [0.95.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.94.3...panel-de-control-v0.95.0) (2026-11-23)


### Español

* **Warframe ya funciona con Escaladores:** Al abrir el juego, su lanzador borraba los archivos del escalador y la instalación salía rota cada vez. Ahora Panel de Control los protege y los carga de una forma que Warframe sí acepta. En la ficha del juego verás cómo pasarlo a DirectX 12 y elegir DLSS, que es como funciona.
* **Red Dead Redemption 2 pasa solo a DirectX 12:** En Vulkan, que es como arranca por defecto, el juego se cerraba al activar FSR 2 con el escalador. Ahora Panel de Control lo cambia a DirectX 12 al instalar el escalador y lo deja como estaba al quitarlo.
* **Puedes dejar que el juego decida la calidad:** Con el nuevo interruptor Usar la calidad del juego, el preset de calidad del juego y el menú de OptiScaler vuelven a cambiar la resolución. Antes la calidad de Panel de Control los anulaba.
* **Resident Evil Village tiene su propio escalado:** Ahora se instala igual que en los otros Resident Evil, con su versión de REFramework, y solo hace falta descargar el plugin que se indica en la ficha.
* **La descarga de un mod ya no se queda esperando para siempre:** Si el archivo no llega a Descargas en 15 minutos, la ficha te lo dice para que lo vuelvas a descargar o lo elijas a mano.
* **Los temas pueden dar estilo a más controles:** Algunos botones y desplegables de Panel de Control ya se pueden personalizar desde los temas.

### English

* **Warframe now works with Upscalers:** When the game started, its launcher deleted the upscaler files and the install came out broken every time. Panel de Control now protects them and loads them in a way Warframe accepts. The game's page shows how to switch it to DirectX 12 and pick DLSS, which is how it works.
* **Red Dead Redemption 2 switches to DirectX 12 on its own:** In Vulkan, its default, the game quit when FSR 2 was turned on with the upscaler. Panel de Control now switches it to DirectX 12 when installing the upscaler and puts it back when removing it.
* **You can let the game decide the quality:** With the new Use the game's quality switch, the game's quality preset and OptiScaler's menu change the resolution again. Before, Panel de Control's quality overrode them.
* **Resident Evil Village gets its own upscaling:** It now installs like the other Resident Evil games, with its own REFramework build, and you only need to download the plugin shown on its page.
* **A mod download no longer waits forever:** If the file doesn't reach Downloads within 15 minutes, the page tells you so you can download it again or pick it by hand.
* **Themes can style more controls:** Some Panel de Control buttons and folds can now be customised by themes.

### Italiano

* **Warframe ora funziona con Upscaler:** All'avvio del gioco, il suo launcher cancellava i file dell'upscaler e l'installazione risultava rotta ogni volta. Ora Panel de Control li protegge e li carica in un modo che Warframe accetta. Nella scheda del gioco trovi come passarlo a DirectX 12 e scegliere DLSS, che è come funziona.
* **Red Dead Redemption 2 passa da solo a DirectX 12:** In Vulkan, che è l'impostazione predefinita, il gioco si chiudeva attivando FSR 2 con l'upscaler. Ora Panel de Control lo passa a DirectX 12 quando installi l'upscaler e lo rimette com'era quando lo togli.
* **Puoi lasciare che sia il gioco a decidere la qualità:** Con il nuovo interruttore Usa la qualità del gioco, il preset di qualità del gioco e il menu di OptiScaler tornano a cambiare la risoluzione. Prima la qualità di Panel de Control li annullava.
* **Resident Evil Village ha il suo upscaling:** Ora si installa come negli altri Resident Evil, con la sua versione di REFramework, e basta scaricare il plugin indicato nella scheda.
* **Il download di una mod non resta più in attesa all'infinito:** Se il file non arriva in Download entro 15 minuti, la scheda te lo dice così puoi riscaricarlo o sceglierlo a mano.
* **I temi possono personalizzare più controlli:** Alcuni pulsanti e menu a comparsa di Panel de Control ora si possono personalizzare dai temi.

### Deutsch

* **Warframe funktioniert jetzt mit Upscaler:** Beim Start löschte der Launcher des Spiels die Upscaler-Dateien, und die Installation war jedes Mal kaputt. Jetzt schützt Panel de Control sie und lädt sie so, dass Warframe sie annimmt. Auf der Seite des Spiels steht, wie du auf DirectX 12 umstellst und DLSS wählst, denn so funktioniert es.
* **Red Dead Redemption 2 wechselt von selbst zu DirectX 12:** Unter Vulkan, der Standardeinstellung, beendete sich das Spiel, sobald FSR 2 mit dem Upscaler aktiviert wurde. Jetzt stellt Panel de Control beim Installieren des Upscalers auf DirectX 12 um und setzt es beim Entfernen zurück.
* **Du kannst die Qualität dem Spiel überlassen:** Mit dem neuen Schalter Qualität des Spiels verwenden ändern die Qualitätsvoreinstellung des Spiels und das OptiScaler-Menü wieder die Auflösung. Vorher hat die Qualität von Panel de Control sie überschrieben.
* **Resident Evil Village bekommt sein eigenes Upscaling:** Es wird jetzt wie die anderen Resident-Evil-Spiele installiert, mit seiner eigenen REFramework-Version, und du musst nur das auf seiner Seite genannte Plugin herunterladen.
* **Ein Mod-Download wartet nicht mehr ewig:** Kommt die Datei nicht innerhalb von 15 Minuten in Downloads an, sagt dir die Seite Bescheid, damit du sie erneut herunterlädst oder von Hand auswählst.
* **Themes können mehr Bedienelemente gestalten:** Einige Schaltflächen und Klappbereiche von Panel de Control lassen sich jetzt über Themes anpassen.

### Português (Brasil)

* **Warframe agora funciona com o Upscalers:** Ao abrir o jogo, o launcher dele apagava os arquivos do upscaler e a instalação ficava quebrada toda vez. Agora o Panel de Control protege esses arquivos e os carrega de um jeito que o Warframe aceita. Na página do jogo você vê como passar para DirectX 12 e escolher DLSS, que é como funciona.
* **Red Dead Redemption 2 muda sozinho para DirectX 12:** Em Vulkan, que é o padrão, o jogo fechava ao ativar o FSR 2 com o upscaler. Agora o Panel de Control muda para DirectX 12 ao instalar o upscaler e volta como estava ao removê-lo.
* **Você pode deixar o jogo decidir a qualidade:** Com o novo botão Usar a qualidade do jogo, a predefinição de qualidade do jogo e o menu do OptiScaler voltam a mudar a resolução. Antes, a qualidade do Panel de Control se sobrepunha a eles.
* **Resident Evil Village tem seu próprio upscaling:** Agora ele é instalado como os outros Resident Evil, com sua própria versão do REFramework, e só é preciso baixar o plugin indicado na página.
* **O download de um mod não fica mais esperando para sempre:** Se o arquivo não chegar em Downloads em 15 minutos, a página avisa para você baixar de novo ou escolher na mão.
* **Os temas podem personalizar mais controles:** Alguns botões e seções recolhíveis do Panel de Control agora podem ser personalizados pelos temas.

### Français

* **Warframe fonctionne maintenant avec Upscalers :** Au lancement du jeu, son launcher supprimait les fichiers de l'upscaler et l'installation était cassée à chaque fois. Panel de Control les protège maintenant et les charge d'une façon que Warframe accepte. La page du jeu indique comment passer en DirectX 12 et choisir DLSS, car c'est ainsi qu'il fonctionne.
* **Red Dead Redemption 2 passe tout seul en DirectX 12 :** En Vulkan, son réglage par défaut, le jeu se fermait quand FSR 2 était activé avec l'upscaler. Panel de Control le passe maintenant en DirectX 12 à l'installation de l'upscaler et le remet comme avant quand vous le retirez.
* **Vous pouvez laisser le jeu décider de la qualité :** Avec le nouvel interrupteur Utiliser la qualité du jeu, le préréglage de qualité du jeu et le menu d'OptiScaler changent de nouveau la résolution. Avant, la qualité de Panel de Control les remplaçait.
* **Resident Evil Village a son propre upscaling :** Il s'installe maintenant comme les autres Resident Evil, avec sa propre version de REFramework, et il suffit de télécharger le plugin indiqué sur sa page.
* **Le téléchargement d'un mod n'attend plus indéfiniment :** Si le fichier n'arrive pas dans Téléchargements en 15 minutes, la page vous le signale pour que vous le téléchargiez de nouveau ou le choisissiez à la main.
* **Les thèmes peuvent personnaliser plus de contrôles :** Certains boutons et volets de Panel de Control peuvent maintenant être personnalisés par les thèmes.

## [0.94.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.94.2...panel-de-control-v0.94.3) (2026-11-23)


### Español

* **Escaladores enseña enseguida los juegos que no son de Steam:** Los accesos directos que añades a Steam tardaban mucho en salir en Escaladores, o no salían, porque esperaban a que se revisara toda tu biblioteca. Ahora aparecen en cuanto están listos.
* **Panel ya no se queda colgado mientras Escaladores revisa tus juegos:** Al abrir Escaladores, Potencia y otras secciones podían quedarse cargando varios segundos. Ahora Panel sigue respondiendo mientras revisa los juegos.
* **Mako se instala aunque quedara una instalación a medias:** Si una instalación anterior de Mako se había cortado, activarlo daba fallo una y otra vez. Ahora Panel limpia lo que quedó y lo instala.
* **El TDP de la Legion Go S ya no desaparece a mitad de partida:** En algunos modelos el TDP dejaba de estar disponible jugando y no volvía hasta reiniciar. Además, cuando se levanta el límite por batería baja, tu TDP se vuelve a aplicar sin tener que apagar la pantalla.
* **El HUD ya no enseña el consumo de CPU y GPU a 0 W en equipos Intel:** Esas lecturas siempre marcaban 0 porque el sistema no las da. Ahora se ocultan.
* **Ambiente avisa cuando no puede poner tráileres:** Si el fondo lo pone tu tema, los tráileres de los juegos no se ven. Ahora Ambiente te lo dice y te deja usar su fondo.
* **Los ajustes de color de Pantalla van de uno en uno:** Antes saltaban de cinco en cinco y costaba afinar.
* **Quitar MangoHud en Parámetros lo quita de verdad:** Al desmarcarlo, a veces la superposición seguía apareciendo. Ahora la opción controla también la variable que lo activaba.
* **Loop muestra las horas de los juegos que no son de Steam:** En el Inicio de Loop salían como nunca jugados. Actualiza Loop desde Temas para verlo.

### English

* **Upscalers shows non-Steam games right away:** Shortcuts you add to Steam took a long time to show up in Upscalers, or never did, because they waited for your whole library to be checked. They now appear as soon as they're ready.
* **Panel no longer hangs while Upscalers checks your games:** Opening Upscalers could leave Power and other sections loading for several seconds. Panel now keeps responding while it checks the games.
* **Mako installs even after an interrupted install:** If an earlier Mako install was cut short, turning it on failed every time. Panel now cleans up what was left and installs it.
* **The Legion Go S TDP no longer disappears mid-game:** On some models the TDP became unavailable while playing and didn't come back until a restart. Also, once the low-battery limit is lifted, your TDP is applied again without turning the screen off.
* **The HUD no longer shows CPU and GPU power at 0 W on Intel devices:** Those readings always showed 0 because the system doesn't provide them. They're now hidden.
* **Ambient tells you when it can't play trailers:** If your theme draws the background, game trailers don't show. Ambient now tells you and lets you use its own background.
* **Display colour settings move one step at a time:** They used to jump in steps of five, which made fine-tuning hard.
* **Turning MangoHud off in Parameters really turns it off:** After unticking it, the overlay sometimes kept showing up. The option now also controls the variable that turned it on.
* **Loop shows the playtime of non-Steam games:** On Loop's Home they showed up as never played. Update Loop from Themes to see it.

### Italiano

* **Upscaler mostra subito i giochi non Steam:** Le scorciatoie che aggiungi a Steam ci mettevano tanto a comparire in Upscaler, o non comparivano, perché aspettavano il controllo di tutta la libreria. Ora compaiono appena sono pronte.
* **Panel non si blocca più mentre Upscaler controlla i tuoi giochi:** Aprendo Upscaler, Potenza e altre sezioni potevano restare a caricare per diversi secondi. Ora Panel continua a rispondere mentre controlla i giochi.
* **Mako si installa anche dopo un'installazione interrotta:** Se un'installazione precedente di Mako si era interrotta, attivarlo falliva ogni volta. Ora Panel ripulisce ciò che era rimasto e lo installa.
* **Il TDP della Legion Go S non sparisce più a metà partita:** Su alcuni modelli il TDP smetteva di essere disponibile mentre giocavi e tornava solo riavviando. Inoltre, quando viene tolto il limite per batteria scarica, il tuo TDP viene riapplicato senza dover spegnere lo schermo.
* **L'HUD non mostra più il consumo di CPU e GPU a 0 W sui dispositivi Intel:** Quelle letture segnavano sempre 0 perché il sistema non le fornisce. Ora sono nascoste.
* **Atmosfera avvisa quando non può mostrare i trailer:** Se lo sfondo lo disegna il tuo tema, i trailer dei giochi non si vedono. Ora Atmosfera te lo dice e ti lascia usare il suo sfondo.
* **Le regolazioni del colore in Schermo vanno di uno in uno:** Prima saltavano di cinque in cinque ed era difficile regolarle con precisione.
* **Togliere MangoHud in Parametri lo toglie davvero:** Dopo averlo deselezionato, a volte l'overlay continuava a comparire. Ora l'opzione controlla anche la variabile che lo attivava.
* **Loop mostra le ore dei giochi non Steam:** Nella Home di Loop risultavano mai giocati. Aggiorna Loop da Temi per vederle.

### Deutsch

* **Upscaler zeigt Nicht-Steam-Spiele sofort:** Verknüpfungen, die du zu Steam hinzufügst, brauchten lange, bis sie in Upscaler erschienen, oder tauchten gar nicht auf, weil sie auf die Prüfung deiner ganzen Bibliothek warteten. Jetzt erscheinen sie, sobald sie bereit sind.
* **Panel hängt nicht mehr, während Upscaler deine Spiele prüft:** Beim Öffnen von Upscaler konnten Leistung und andere Bereiche mehrere Sekunden lang laden. Jetzt reagiert Panel weiter, während es die Spiele prüft.
* **Mako lässt sich auch nach einer abgebrochenen Installation installieren:** Wenn eine frühere Mako-Installation abgebrochen war, schlug das Einschalten jedes Mal fehl. Jetzt räumt Panel die Reste auf und installiert es.
* **Der TDP der Legion Go S verschwindet nicht mehr mitten im Spiel:** Bei manchen Modellen war der TDP beim Spielen plötzlich nicht mehr verfügbar und kam erst nach einem Neustart zurück. Außerdem wird dein TDP wieder angewendet, sobald die Begrenzung bei niedrigem Akku aufgehoben ist, ohne dass du den Bildschirm ausschalten musst.
* **Das HUD zeigt auf Intel-Geräten keinen CPU- und GPU-Verbrauch von 0 W mehr:** Diese Werte standen immer auf 0, weil das System sie nicht liefert. Jetzt werden sie ausgeblendet.
* **Ambiente sagt Bescheid, wenn es keine Trailer abspielen kann:** Wenn dein Theme den Hintergrund zeichnet, sind Spieltrailer nicht zu sehen. Jetzt sagt Ambiente dir das und lässt dich seinen eigenen Hintergrund nutzen.
* **Die Farbregler unter Bildschirm gehen in Einerschritten:** Vorher sprangen sie in Fünferschritten, und Feineinstellung war schwer.
* **MangoHud unter Startoptionen auszuschalten, schaltet es wirklich aus:** Nach dem Abwählen tauchte das Overlay manchmal trotzdem auf. Jetzt steuert die Option auch die Variable, die es eingeschaltet hat.
* **Loop zeigt die Spielzeit von Nicht-Steam-Spielen:** Auf dem Home von Loop galten sie als nie gespielt. Aktualisiere Loop unter Themes, um sie zu sehen.

### Português (Brasil)

* **Upscalers mostra na hora os jogos que não são da Steam:** Os atalhos que você adiciona ao Steam demoravam muito para aparecer no Upscalers, ou nem apareciam, porque esperavam a verificação da biblioteca inteira. Agora aparecem assim que ficam prontos.
* **O Panel não trava mais enquanto o Upscalers verifica seus jogos:** Ao abrir o Upscalers, Potência e outras seções podiam ficar carregando por vários segundos. Agora o Panel continua respondendo enquanto verifica os jogos.
* **O Mako instala mesmo depois de uma instalação interrompida:** Se uma instalação anterior do Mako tinha sido cortada, ativar dava erro toda vez. Agora o Panel limpa o que sobrou e instala.
* **O TDP do Legion Go S não some mais no meio da partida:** Em alguns modelos o TDP deixava de estar disponível durante o jogo e só voltava reiniciando. Além disso, quando o limite de bateria baixa é liberado, seu TDP volta a ser aplicado sem precisar desligar a tela.
* **O HUD não mostra mais o consumo de CPU e GPU em 0 W em aparelhos Intel:** Essas leituras sempre marcavam 0 porque o sistema não as fornece. Agora ficam ocultas.
* **O Ambiente avisa quando não consegue mostrar trailers:** Se o fundo é desenhado pelo seu tema, os trailers dos jogos não aparecem. Agora o Ambiente avisa e deixa você usar o fundo dele.
* **Os ajustes de cor em Tela vão de um em um:** Antes pulavam de cinco em cinco e era difícil ajustar com precisão.
* **Desligar o MangoHud em Opções de inicialização desliga de verdade:** Depois de desmarcar, às vezes a sobreposição continuava aparecendo. Agora a opção controla também a variável que o ativava.
* **O Loop mostra as horas dos jogos que não são da Steam:** Na tela inicial do Loop eles apareciam como nunca jogados. Atualize o Loop em Temas para ver.

### Français

* **Upscalers affiche tout de suite les jeux non Steam :** Les raccourcis que vous ajoutez à Steam mettaient longtemps à apparaître dans Upscalers, voire jamais, parce qu'ils attendaient la vérification de toute votre bibliothèque. Ils apparaissent maintenant dès qu'ils sont prêts.
* **Panel ne se fige plus pendant qu'Upscalers vérifie vos jeux :** En ouvrant Upscalers, Puissance et d'autres sections pouvaient rester en chargement plusieurs secondes. Panel continue maintenant de répondre pendant la vérification des jeux.
* **Mako s'installe même après une installation interrompue :** Si une installation précédente de Mako avait été coupée, l'activer échouait à chaque fois. Panel nettoie maintenant ce qui restait et l'installe.
* **Le TDP de la Legion Go S ne disparaît plus en pleine partie :** Sur certains modèles, le TDP n'était plus disponible en jeu et ne revenait qu'après un redémarrage. En plus, quand la limite de batterie faible est levée, votre TDP est de nouveau appliqué sans avoir à éteindre l'écran.
* **Le HUD n'affiche plus la consommation CPU et GPU à 0 W sur les appareils Intel :** Ces valeurs affichaient toujours 0 parce que le système ne les fournit pas. Elles sont maintenant masquées.
* **Ambiance prévient quand les bandes-annonces ne peuvent pas s'afficher :** Si le fond est dessiné par votre thème, les bandes-annonces des jeux ne s'affichent pas. Ambiance vous le dit maintenant et vous laisse utiliser son propre fond.
* **Les réglages de couleur d'Écran avancent d'un cran à la fois :** Avant, ils sautaient de cinq en cinq et c'était difficile d'affiner.
* **Désactiver MangoHud dans Lancement le désactive vraiment :** Après l'avoir décoché, la surimpression continuait parfois de s'afficher. L'option contrôle maintenant aussi la variable qui l'activait.
* **Loop affiche le temps de jeu des jeux non Steam :** Sur l'accueil de Loop, ils apparaissaient comme jamais joués. Mettez Loop à jour depuis Thèmes pour le voir.

## [0.94.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.94.1...panel-de-control-v0.94.2) (2026-11-22)

### Español

* **Al despertar, el perfil de CPU ya no se aplica antes de tiempo:** Si usabas menos núcleos o el SMT desactivado, al volver de la suspensión el equipo podía congelarse o reiniciarse porque el perfil se aplicaba demasiado pronto. Ahora espera a que el equipo termine de despertar. Lo mismo pasa con el TDP y el límite de carga cuando enchufas o desenchufas el cargador justo al despertar.
* **Actualizar un tema que estás usando ya no bloquea Steam:** Al instalar la versión nueva de un tema activo, Steam podía quedarse sin responder. Ahora el tema se para antes de cambiar sus archivos y vuelve a arrancar con la versión nueva.
* **Escaladores muestra todos tus juegos instalados:** Algunos juegos de Steam no salían en la lista de Escaladores aunque estaban instalados, sobre todo mientras Steam los actualizaba o si un disco tardaba en responder. Ahora aparecen igualmente.

### English

* **Waking up no longer applies your CPU profile too early:** If you used fewer cores or turned SMT off, coming back from sleep could freeze or restart the device because the profile was applied too soon. It now waits until the device has finished waking up. The same goes for TDP and the charge limit when you plug or unplug the charger right after waking.
* **Updating a theme you're using no longer freezes Steam:** Installing a new version of an active theme could leave Steam unresponsive. The theme now stops before its files change and starts again with the new version.
* **Upscalers shows all your installed games:** Some Steam games didn't show up in the Upscalers list even though they were installed, mostly while Steam was updating them or when a drive was slow to respond. They now show up anyway.

### Italiano

* **Al risveglio il profilo CPU non si applica più troppo presto:** Se usavi meno core o lo SMT disattivato, al ritorno dalla sospensione il dispositivo poteva bloccarsi o riavviarsi perché il profilo veniva applicato troppo presto. Ora aspetta che il dispositivo abbia finito di svegliarsi. Lo stesso vale per il TDP e il limite di carica quando colleghi o scolleghi il caricatore subito dopo il risveglio.
* **Aggiornare un tema che stai usando non blocca più Steam:** Installare la nuova versione di un tema attivo poteva lasciare Steam senza risposta. Ora il tema si ferma prima di cambiare i suoi file e riparte con la nuova versione.
* **Upscaler mostra tutti i tuoi giochi installati:** Alcuni giochi di Steam non comparivano nella lista di Upscaler anche se erano installati, soprattutto mentre Steam li aggiornava o se un disco rispondeva lentamente. Ora compaiono comunque.

### Deutsch

* **Beim Aufwachen greift dein CPU-Profil nicht mehr zu früh:** Wenn du weniger Kerne genutzt oder SMT ausgeschaltet hattest, konnte das Gerät nach dem Ruhezustand einfrieren oder neu starten, weil das Profil zu früh angewendet wurde. Jetzt wartet es, bis das Gerät ganz aufgewacht ist. Das gilt auch für TDP und Ladelimit, wenn du direkt nach dem Aufwachen das Ladegerät ansteckst oder abziehst.
* **Ein Theme zu aktualisieren, das du gerade nutzt, friert Steam nicht mehr ein:** Die neue Version eines aktiven Themes zu installieren, konnte Steam hängen lassen. Jetzt stoppt das Theme, bevor sich seine Dateien ändern, und startet danach mit der neuen Version.
* **Upscaler zeigt alle deine installierten Spiele:** Manche Steam-Spiele fehlten in der Liste von Upscaler, obwohl sie installiert waren, vor allem während Steam sie aktualisierte oder wenn ein Laufwerk langsam antwortete. Jetzt erscheinen sie trotzdem.

### Português (Brasil)

* **Ao acordar, o perfil de CPU não é mais aplicado cedo demais:** Se você usava menos núcleos ou o SMT desligado, ao voltar da suspensão o aparelho podia travar ou reiniciar porque o perfil era aplicado cedo demais. Agora ele espera o aparelho terminar de acordar. O mesmo vale para o TDP e o limite de carga quando você conecta ou desconecta o carregador logo depois de acordar.
* **Atualizar um tema que você está usando não trava mais o Steam:** Instalar a versão nova de um tema ativo podia deixar o Steam sem responder. Agora o tema para antes de trocar os arquivos e volta a funcionar com a versão nova.
* **Upscalers mostra todos os seus jogos instalados:** Alguns jogos da Steam não apareciam na lista do Upscalers mesmo instalados, principalmente enquanto o Steam os atualizava ou quando um disco demorava para responder. Agora eles aparecem mesmo assim.

### Français

* **Au réveil, votre profil CPU ne s'applique plus trop tôt :** Si vous utilisiez moins de cœurs ou le SMT désactivé, l'appareil pouvait se figer ou redémarrer en sortant de veille parce que le profil s'appliquait trop tôt. Il attend maintenant que l'appareil ait fini de se réveiller. C'est pareil pour le TDP et la limite de charge quand vous branchez ou débranchez le chargeur juste après le réveil.
* **Mettre à jour un thème que vous utilisez ne bloque plus Steam :** Installer la nouvelle version d'un thème actif pouvait laisser Steam sans réponse. Le thème s'arrête maintenant avant que ses fichiers changent et redémarre avec la nouvelle version.
* **Upscalers affiche tous vos jeux installés :** Certains jeux Steam n'apparaissaient pas dans la liste d'Upscalers alors qu'ils étaient installés, surtout pendant que Steam les mettait à jour ou quand un disque tardait à répondre. Ils apparaissent maintenant quand même.

## [0.94.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.94.0...panel-de-control-v0.94.1) (2026-11-19)


### Español

* **Escaladores encuentra tus juegos aunque estén en otra biblioteca:** En algunos equipos, Escaladores decía que un juego no estaba instalado aunque Steam lo abría sin problema, sobre todo con juegos en la tarjeta SD o en otro disco. Ahora busca los juegos en las mismas bibliotecas que usa Steam y, si hace falta, también en los discos conectados.

### English

* **Upscalers finds your games even in another library:** On some devices, Upscalers said a game wasn't installed even though Steam launched it fine, mostly with games on the SD card or another drive. It now looks for games in the same libraries Steam uses and, when needed, on the connected drives too.

### Italiano

* **Upscaler trova i tuoi giochi anche in un'altra libreria:** Su alcuni dispositivi, Upscaler diceva che un gioco non era installato anche se Steam lo avviava senza problemi, soprattutto con giochi sulla scheda SD o su un altro disco. Ora cerca i giochi nelle stesse librerie che usa Steam e, se serve, anche nei dischi collegati.

### Deutsch

* **Upscaler findet deine Spiele auch in einer anderen Bibliothek:** Auf manchen Geräten meldete Upscaler, ein Spiel sei nicht installiert, obwohl Steam es problemlos startete, vor allem bei Spielen auf der SD-Karte oder einem anderen Laufwerk. Jetzt sucht es die Spiele in denselben Bibliotheken wie Steam und bei Bedarf auch auf den angeschlossenen Laufwerken.

### Português (Brasil)

* **Upscalers encontra seus jogos mesmo em outra biblioteca:** Em alguns aparelhos, Upscalers dizia que um jogo não estava instalado mesmo com o Steam abrindo o jogo normalmente, principalmente com jogos no cartão SD ou em outro disco. Agora ele procura os jogos nas mesmas bibliotecas que o Steam usa e, se precisar, também nos discos conectados.

### Français

* **Upscalers trouve vos jeux même dans une autre bibliothèque :** Sur certains appareils, Upscalers indiquait qu'un jeu n'était pas installé alors que Steam le lançait sans souci, surtout pour les jeux sur la carte SD ou sur un autre disque. Il cherche maintenant les jeux dans les mêmes bibliothèques que Steam et, si besoin, aussi sur les disques branchés.

## [0.94.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.93.0...panel-de-control-v0.94.0) (2026-11-19)


### Español

* **Los filtros del fondo también funcionan con temas que pintan su propio fondo:** Si usas un tema que dibuja el fondo de Ambiente a su manera, Difuminado, Oscurecer y Viñeta antes no hacían nada. Ahora se aplican igual que con el fondo normal, siempre que el tema esté actualizado.

### English

* **Background filters also work with themes that paint their own background:** If you use a theme that draws Ambient's background its own way, Blur, Darken and Vignette used to do nothing. They now apply just like on the regular background, as long as the theme is up to date.

### Italiano

* **I filtri dello sfondo funzionano anche con i temi che disegnano il proprio sfondo:** Se usi un tema che disegna lo sfondo di Atmosfera a modo suo, Sfocatura, Scurisci e Vignettatura prima non facevano niente. Ora si applicano come con lo sfondo normale, purché il tema sia aggiornato.

### Deutsch

* **Die Hintergrundfilter gehen jetzt auch mit Themes, die ihren eigenen Hintergrund zeichnen:** Wenn du ein Theme nutzt, das den Hintergrund von Ambiente selbst zeichnet, haben Weichzeichnen, Abdunkeln und Vignette bisher nichts bewirkt. Jetzt wirken sie wie beim normalen Hintergrund, solange das Theme aktuell ist.

### Português (Brasil)

* **Os filtros do fundo também funcionam com temas que desenham o próprio fundo:** Se você usa um tema que desenha o fundo do Ambiente do jeito dele, Desfoque, Escurecer e Vinheta antes não faziam nada. Agora eles funcionam igual ao fundo normal, desde que o tema esteja atualizado.

### Français

* **Les filtres du fond marchent aussi avec les thèmes qui dessinent leur propre fond :** Si vous utilisez un thème qui dessine le fond d'Ambiance à sa façon, Flou, Assombrir et Vignette n'avaient aucun effet. Ils s'appliquent maintenant comme sur le fond normal, tant que le thème est à jour.

## [0.93.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.92.0...panel-de-control-v0.93.0) (2026-11-19)


### Español

* **Luma se instala solo en 30 juegos más:** Metaphor: ReFantazio, Granblue Fantasy: Relink, Quantum Break, Prey, Dishonored 2, Watch Dogs 2 y 24 juegos de Unreal Engine como Stray, Psychonauts 2 o STAR WARS Jedi: Fallen Order. Al activar el escalador, Panel de Control instala Luma y lo que necesita, igual que ya hacía en Final Fantasy VII Remake y Persona 5 Royal. En estos juegos ya no te pide elegir DLSS en el menú, porque de eso se encarga Luma.
* **Mods para los juegos que los necesitan:** Si un juego necesita un mod para escalar, su ficha muestra una tarjeta con Descargar y Elegir archivo. Descargar abre la página del mod en el navegador de Steam y lo recoge en cuanto termina de bajar, sin salir del modo de juego. Sirven archivos .zip, .7z y .rar, también con contraseña. En cualquier otro juego tienes Añadir un mod.
* **Elden Ring con ERSS-FG, sin tocar nada:** Con el mod ERSS-FG, Panel de Control deja Elden Ring listo para jugar: FSR 4.1.2 y la generación de frames del mod activadas, lo que el mod necesita instalado y el juego arrancando sin el anticheat, así que se juega sin conexión. La píldora del juego muestra ERSS-FG debajo del escalador. Además, el escalador se instala junto al juego y no junto a la guía o el libro de arte.
* **Panel de Control ya no se queda parado al abrir Escaladores:** Con muchos juegos instalados, sobre todo en la tarjeta SD, Panel de Control podía dejar de responder varios segundos mientras revisaba los juegos. Ahora sigue respondiendo.
* **Activar con el juego abierto:** Si activas un escalador por primera vez con el juego abierto, Panel de Control espera a que lo cierres en vez de pedirte una y otra vez que lo cierres antes.
* **Avisos que dicen qué falta:** Si el juego carga OptiScaler pero no escala porque le falta un mod, la ficha te dice qué mod es. Y si tienes una versión de un complemento que no funciona, como pasa en Resident Evil 4, te dice qué versión poner.
* **Filtros del fondo en Ambiente:** En Fondo tienes Difuminado, Oscurecer y Viñeta, para que se lea mejor lo que hay encima. Funcionan con imágenes, vídeos y tráileres. Con el fondo difuminado, la imagen deja de moverse.

### English

* **Luma installs on its own in 30 more games:** Metaphor: ReFantazio, Granblue Fantasy: Relink, Quantum Break, Prey, Dishonored 2, Watch Dogs 2 and 24 Unreal Engine games such as Stray, Psychonauts 2 and STAR WARS Jedi: Fallen Order. When you turn on the upscaler, Panel de Control installs Luma and what it needs, as it already did for Final Fantasy VII Remake and Persona 5 Royal. These games no longer ask you to pick DLSS in their menu, because Luma takes care of it.
* **Mods for the games that need them:** If a game needs a mod to upscale, its page shows a card with Download and Choose file. Download opens the mod's page in Steam's browser and picks the file up as soon as it finishes, without leaving Game Mode. .zip, .7z and .rar files work, including password-protected ones. Any other game has Add a mod.
* **Elden Ring with ERSS-FG, nothing to set up:** With the ERSS-FG mod, Panel de Control gets Elden Ring ready to play: FSR 4.1.2 and the mod's frame generation turned on, what the mod needs installed, and the game starting without the anti-cheat, so it plays offline. The in-game pill shows ERSS-FG under the upscaler. The upscaler also goes next to the game instead of next to the guide or the artbook.
* **Panel de Control no longer freezes when you open Upscalers:** With many games installed, especially on the SD card, Panel de Control could stop responding for several seconds while it checked them. It now keeps responding.
* **Turning it on with the game open:** If you turn on an upscaler for the first time with the game open, Panel de Control waits for you to close it instead of asking you over and over to close it first.
* **Messages that say what is missing:** If the game loads OptiScaler but doesn't upscale because a mod is missing, the page tells you which mod. And if you have a version of an add-on that doesn't work, as happens in Resident Evil 4, it tells you which version to use.
* **Background filters in Ambient:** In Background you now have Blur, Darken and Vignette, so what sits on top is easier to read. They work with images, videos and trailers. While the background is blurred, the picture stops moving.

### Italiano

* **Luma si installa da solo in altri 30 giochi:** Metaphor: ReFantazio, Granblue Fantasy: Relink, Quantum Break, Prey, Dishonored 2, Watch Dogs 2 e 24 giochi Unreal Engine come Stray, Psychonauts 2 o STAR WARS Jedi: Fallen Order. Quando attivi l'upscaler, Panel de Control installa Luma e quello che gli serve, come già faceva con Final Fantasy VII Remake e Persona 5 Royal. In questi giochi non ti chiede più di scegliere DLSS nel menu, perché ci pensa Luma.
* **Mod per i giochi che ne hanno bisogno:** Se un gioco ha bisogno di una mod per l'upscaling, la sua scheda mostra una scheda con Scarica e Scegli file. Scarica apre la pagina della mod nel browser di Steam e prende il file appena finisce di scaricarsi, senza uscire dalla Modalità gioco. Vanno bene file .zip, .7z e .rar, anche protetti da password. In qualsiasi altro gioco hai Aggiungi una mod.
* **Elden Ring con ERSS-FG, senza toccare niente:** Con la mod ERSS-FG, Panel de Control prepara Elden Ring per giocare: FSR 4.1.2 e la generazione di frame della mod attive, quello che serve alla mod installato e il gioco che parte senza anticheat, quindi si gioca offline. La pillola del gioco mostra ERSS-FG sotto l'upscaler. Inoltre l'upscaler si installa accanto al gioco e non accanto alla guida o all'artbook.
* **Panel de Control non si blocca più aprendo Upscaler:** Con molti giochi installati, soprattutto sulla scheda SD, Panel de Control poteva smettere di rispondere per qualche secondo mentre li controllava. Ora continua a rispondere.
* **Attivarlo con il gioco aperto:** Se attivi un upscaler per la prima volta con il gioco aperto, Panel de Control aspetta che tu lo chiuda invece di chiederti ogni volta di chiuderlo prima.
* **Avvisi che dicono cosa manca:** Se il gioco carica OptiScaler ma non fa l'upscaling perché manca una mod, la scheda ti dice quale. E se hai una versione di un componente aggiuntivo che non funziona, come succede in Resident Evil 4, ti dice quale versione usare.
* **Filtri dello sfondo in Atmosfera:** In Sfondo ora hai Sfocatura, Scurisci e Vignettatura, così quello che c'è sopra si legge meglio. Funzionano con immagini, video e trailer. Con lo sfondo sfocato, l'immagine smette di muoversi.

### Deutsch

* **Luma wird in 30 weiteren Spielen von selbst installiert:** Metaphor: ReFantazio, Granblue Fantasy: Relink, Quantum Break, Prey, Dishonored 2, Watch Dogs 2 und 24 Unreal-Engine-Spiele wie Stray, Psychonauts 2 oder STAR WARS Jedi: Fallen Order. Wenn du den Upscaler einschaltest, installiert Panel de Control Luma und alles, was es braucht, wie schon bei Final Fantasy VII Remake und Persona 5 Royal. Diese Spiele verlangen nicht mehr, dass du im Menü DLSS wählst, denn darum kümmert sich Luma.
* **Mods für Spiele, die eine brauchen:** Braucht ein Spiel eine Mod zum Hochskalieren, zeigt seine Seite eine Karte mit Herunterladen und Datei wählen. Herunterladen öffnet die Seite der Mod im Steam-Browser und übernimmt die Datei, sobald der Download fertig ist, ohne den Spielmodus zu verlassen. .zip-, .7z- und .rar-Dateien gehen, auch mit Passwort. Bei jedem anderen Spiel gibt es Mod hinzufügen.
* **Elden Ring mit ERSS-FG, ohne etwas einzustellen:** Mit der Mod ERSS-FG macht Panel de Control Elden Ring spielbereit: FSR 4.1.2 und die Frame-Generierung der Mod sind an, was die Mod braucht, ist installiert, und das Spiel startet ohne Anti-Cheat, also offline. Die Pille im Spiel zeigt ERSS-FG unter dem Upscaler. Außerdem landet der Upscaler neben dem Spiel und nicht neben dem Guide oder dem Artbook.
* **Panel de Control hängt beim Öffnen von Upscaler nicht mehr:** Mit vielen installierten Spielen, vor allem auf der SD-Karte, konnte Panel de Control einige Sekunden nicht reagieren, während es sie prüfte. Jetzt reagiert es weiter.
* **Einschalten bei offenem Spiel:** Schaltest du einen Upscaler zum ersten Mal bei offenem Spiel ein, wartet Panel de Control, bis du es schließt, statt dich immer wieder aufzufordern, es vorher zu schließen.
* **Hinweise, die sagen, was fehlt:** Lädt das Spiel OptiScaler, skaliert aber nicht hoch, weil eine Mod fehlt, sagt dir die Seite, welche. Und wenn du eine Version einer Erweiterung hast, die nicht funktioniert, wie bei Resident Evil 4, sagt sie dir, welche Version du brauchst.
* **Hintergrundfilter in Ambiente:** Unter Hintergrund gibt es jetzt Weichzeichnen, Abdunkeln und Vignette, damit sich lesen lässt, was darüber liegt. Sie funktionieren mit Bildern, Videos und Trailern. Ist der Hintergrund weichgezeichnet, bewegt sich das Bild nicht mehr.

### Português (Brasil)

* **O Luma se instala sozinho em mais 30 jogos:** Metaphor: ReFantazio, Granblue Fantasy: Relink, Quantum Break, Prey, Dishonored 2, Watch Dogs 2 e 24 jogos de Unreal Engine como Stray, Psychonauts 2 e STAR WARS Jedi: Fallen Order. Quando você ativa o upscaler, o Panel de Control instala o Luma e o que ele precisa, como já fazia em Final Fantasy VII Remake e Persona 5 Royal. Esses jogos não pedem mais que você escolha DLSS no menu, porque o Luma cuida disso.
* **Mods para os jogos que precisam:** Se um jogo precisa de um mod para fazer upscaling, a página dele mostra um cartão com Baixar e Escolher arquivo. Baixar abre a página do mod no navegador do Steam e pega o arquivo assim que o download termina, sem sair do Modo Jogo. Funcionam arquivos .zip, .7z e .rar, inclusive com senha. Em qualquer outro jogo você tem Adicionar um mod.
* **Elden Ring com ERSS-FG, sem mexer em nada:** Com o mod ERSS-FG, o Panel de Control deixa Elden Ring pronto para jogar: FSR 4.1.2 e a geração de quadros do mod ativadas, o que o mod precisa instalado e o jogo abrindo sem o anticheat, então ele roda offline. A pílula do jogo mostra ERSS-FG embaixo do upscaler. Além disso, o upscaler é instalado junto do jogo e não junto do guia ou do artbook.
* **O Panel de Control não trava mais ao abrir Upscalers:** Com muitos jogos instalados, principalmente no cartão SD, o Panel de Control podia parar de responder por alguns segundos enquanto verificava os jogos. Agora ele continua respondendo.
* **Ativar com o jogo aberto:** Se você ativar um upscaler pela primeira vez com o jogo aberto, o Panel de Control espera você fechar o jogo, em vez de pedir toda hora para fechar antes.
* **Avisos que dizem o que falta:** Se o jogo carrega o OptiScaler mas não faz upscaling porque falta um mod, a página diz qual mod é. E se você tiver uma versão de um complemento que não funciona, como acontece em Resident Evil 4, ela diz qual versão usar.
* **Filtros do fundo no Ambiente:** Em Fundo agora você tem Desfoque, Escurecer e Vinheta, para ficar mais fácil ler o que está por cima. Funcionam com imagens, vídeos e trailers. Com o fundo desfocado, a imagem para de se mexer.

### Français

* **Luma s'installe tout seul dans 30 jeux de plus :** Metaphor: ReFantazio, Granblue Fantasy: Relink, Quantum Break, Prey, Dishonored 2, Watch Dogs 2 et 24 jeux Unreal Engine comme Stray, Psychonauts 2 ou STAR WARS Jedi: Fallen Order. Quand vous activez l'upscaler, Panel de Control installe Luma et ce dont il a besoin, comme il le faisait déjà pour Final Fantasy VII Remake et Persona 5 Royal. Ces jeux ne vous demandent plus de choisir DLSS dans leur menu, car Luma s'en charge.
* **Des mods pour les jeux qui en ont besoin :** Si un jeu a besoin d'un mod pour l'upscaling, sa page affiche une carte avec Télécharger et Choisir un fichier. Télécharger ouvre la page du mod dans le navigateur de Steam et récupère le fichier dès la fin du téléchargement, sans quitter le mode Jeu. Les fichiers .zip, .7z et .rar fonctionnent, y compris avec mot de passe. Dans tous les autres jeux, vous avez Ajouter un mod.
* **Elden Ring avec ERSS-FG, sans rien régler :** Avec le mod ERSS-FG, Panel de Control prépare Elden Ring : FSR 4.1.2 et la génération d'images du mod activés, ce dont le mod a besoin installé, et le jeu qui démarre sans l'anti-triche, donc il se joue hors ligne. La pastille du jeu affiche ERSS-FG sous l'upscaler. En plus, l'upscaler s'installe à côté du jeu et non à côté du guide ou de l'artbook.
* **Panel de Control ne se fige plus à l'ouverture d'Upscalers :** Avec beaucoup de jeux installés, surtout sur la carte SD, Panel de Control pouvait ne plus répondre pendant quelques secondes le temps de les vérifier. Il continue maintenant de répondre.
* **Activer avec le jeu ouvert :** Si vous activez un upscaler pour la première fois avec le jeu ouvert, Panel de Control attend que vous le fermiez au lieu de vous demander sans arrêt de le fermer d'abord.
* **Des messages qui disent ce qui manque :** Si le jeu charge OptiScaler mais ne fait pas d'upscaling parce qu'il manque un mod, la page vous dit lequel. Et si vous avez une version d'un module qui ne fonctionne pas, comme dans Resident Evil 4, elle vous dit quelle version utiliser.
* **Filtres du fond dans Ambiance :** Dans Fond, vous avez maintenant Flou, Assombrir et Vignette, pour mieux lire ce qui est au premier plan. Ils fonctionnent avec les images, les vidéos et les bandes-annonces. Quand le fond est flou, l'image ne bouge plus.

## [0.92.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.91.1...panel-de-control-v0.92.0) (2026-11-18)


### Español

* **Generación de frames con Apex Neural Rendering (Beta):** En juegos DX12 que tienen Generación de frames de DLSS, con gráfica AMD, ya puedes elegir Apex ANR en el selector de generación de frames. Panel pasa el juego a OptiScaler 10 con FSR 4.1.2 y lo deja todo listo; tú solo activas la Generación de frames de DLSS en el juego. Varios juegos traen una nota con las opciones exactas de su menú, y la píldora del juego te dice si está generando frames.
* **Mako 5:** Ahora puedes elegir Mako 5 junto a Mako 4 Lossless. Trae su propio modelo de generación de frames, así que no necesitas tener Lossless Scaling. La píldora, las portadas y la lista de juegos dicen qué versión estás usando.
* **Mako responde mientras se descarga:** El estado de Mako ya no se queda colgado mientras baja. Y si las opciones de lanzamiento del juego pierden lo que había puesto Panel, al guardar se vuelven a poner.
* **Arreglos en algunos juegos:** Cyberpunk 2077 se salta su lanzador, que se quedaba colgado, y Deep Rock Galactic arranca en DX12. En The Last of Us Part II y Spider-Man 2, Panel ya no confunde el programa de informes de errores con el juego.

### English

* **Frame generation with Apex Neural Rendering (Beta):** In DX12 games that have DLSS Frame Generation, on AMD graphics, you can now pick Apex ANR in the frame generation selector. Panel moves the game to OptiScaler 10 with FSR 4.1.2 and sets everything up; you just turn on DLSS Frame Generation in the game. Several games come with a note listing the exact options to set in their menu, and the in-game pill tells you whether it is generating frames.
* **Mako 5:** You can now pick Mako 5 next to Mako 4 Lossless. It comes with its own frame generation model, so you don't need Lossless Scaling. The pill, covers and game list show which version you are using.
* **Mako keeps responding while it downloads:** Mako's status no longer hangs while it downloads. And if the game's launch options lose what Panel had added, saving puts it back.
* **Fixes for some games:** Cyberpunk 2077 skips its launcher, which used to hang, and Deep Rock Galactic starts in DX12. In The Last of Us Part II and Spider-Man 2, Panel no longer mistakes the crash reporter for the game.

### Italiano

* **Generazione di frame con Apex Neural Rendering (Beta):** Nei giochi DX12 che hanno la Generazione di frame DLSS, con grafica AMD, ora puoi scegliere Apex ANR nel selettore della generazione di frame. Panel passa il gioco a OptiScaler 10 con FSR 4.1.2 e prepara tutto; tu devi solo attivare la Generazione di frame DLSS nel gioco. Diversi giochi hanno una nota con le opzioni esatte da impostare nel loro menu, e la pillola del gioco ti dice se sta generando frame.
* **Mako 5:** Ora puoi scegliere Mako 5 accanto a Mako 4 Lossless. Ha un suo modello di generazione di frame, quindi non ti serve Lossless Scaling. La pillola, le copertine e l'elenco dei giochi mostrano quale versione stai usando.
* **Mako risponde mentre si scarica:** Lo stato di Mako non si blocca più durante il download. E se le opzioni di avvio del gioco perdono quello che aveva messo Panel, salvando vengono rimesse.
* **Correzioni per alcuni giochi:** Cyberpunk 2077 salta il suo launcher, che si bloccava, e Deep Rock Galactic si avvia in DX12. In The Last of Us Part II e Spider-Man 2, Panel non scambia più il programma di segnalazione errori per il gioco.

### Deutsch

* **Frame-Generierung mit Apex Neural Rendering (Beta):** In DX12-Spielen mit DLSS Frame Generation kannst du mit AMD-Grafik jetzt Apex ANR in der Auswahl der Frame-Generierung wählen. Panel stellt das Spiel auf OptiScaler 10 mit FSR 4.1.2 um und richtet alles ein; du schaltest nur DLSS Frame Generation im Spiel ein. Mehrere Spiele haben einen Hinweis mit den genauen Optionen für ihr Menü, und die Pille im Spiel zeigt dir, ob Frames generiert werden.
* **Mako 5:** Du kannst jetzt Mako 5 neben Mako 4 Lossless wählen. Es bringt ein eigenes Modell für die Frame-Generierung mit, du brauchst also kein Lossless Scaling. Pille, Cover und Spieleliste zeigen, welche Version du nutzt.
* **Mako reagiert auch während des Downloads:** Der Status von Mako hängt beim Herunterladen nicht mehr. Und wenn die Startoptionen des Spiels verlieren, was Panel eingetragen hatte, werden sie beim Speichern wieder gesetzt.
* **Korrekturen für einige Spiele:** Cyberpunk 2077 überspringt seinen Launcher, der hängen blieb, und Deep Rock Galactic startet in DX12. Bei The Last of Us Part II und Spider-Man 2 hält Panel das Programm für Fehlerberichte nicht mehr für das Spiel.

### Português (Brasil)

* **Geração de quadros com Apex Neural Rendering (Beta):** Em jogos DX12 que têm Geração de quadros DLSS, com placa AMD, agora você pode escolher Apex ANR no seletor de geração de quadros. O Panel passa o jogo para o OptiScaler 10 com FSR 4.1.2 e deixa tudo pronto; você só ativa a Geração de quadros DLSS no jogo. Vários jogos vêm com uma nota com as opções exatas do menu, e a pílula do jogo mostra se ele está gerando quadros.
* **Mako 5:** Agora você pode escolher o Mako 5 ao lado do Mako 4 Lossless. Ele traz seu próprio modelo de geração de quadros, então você não precisa ter o Lossless Scaling. A pílula, as capas e a lista de jogos mostram qual versão você está usando.
* **O Mako responde enquanto baixa:** O status do Mako não trava mais durante o download. E se as opções de inicialização do jogo perderem o que o Panel tinha colocado, ao salvar elas voltam.
* **Correções em alguns jogos:** Cyberpunk 2077 pula o próprio launcher, que travava, e Deep Rock Galactic abre em DX12. Em The Last of Us Part II e Spider-Man 2, o Panel não confunde mais o programa de relatório de erros com o jogo.

### Français

* **Génération d'images avec Apex Neural Rendering (Bêta) :** Dans les jeux DX12 qui ont la Génération d'images DLSS, avec une carte graphique AMD, tu peux maintenant choisir Apex ANR dans le sélecteur de génération d'images. Panel passe le jeu sur OptiScaler 10 avec FSR 4.1.2 et prépare tout ; tu n'as qu'à activer la Génération d'images DLSS dans le jeu. Plusieurs jeux ont une note avec les options exactes à régler dans leur menu, et la pastille du jeu t'indique s'il génère des images.
* **Mako 5 :** Tu peux maintenant choisir Mako 5 à côté de Mako 4 Lossless. Il a son propre modèle de génération d'images, donc tu n'as pas besoin de Lossless Scaling. La pastille, les jaquettes et la liste des jeux indiquent quelle version tu utilises.
* **Mako répond pendant son téléchargement :** L'état de Mako ne reste plus bloqué pendant le téléchargement. Et si les options de lancement du jeu perdent ce que Panel avait ajouté, elles sont remises quand tu enregistres.
* **Corrections pour certains jeux :** Cyberpunk 2077 passe son lanceur, qui restait bloqué, et Deep Rock Galactic démarre en DX12. Dans The Last of Us Part II et Spider-Man 2, Panel ne prend plus le programme de rapport d'erreurs pour le jeu.

## [0.91.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.91.0...panel-de-control-v0.91.1) (2026-11-18)


### Español

* **La app de escritorio vuelve a abrirse bien:** En Windows, al abrir Panel de Control fuera de la Game Bar solo se veía el nombre del equipo, sin ninguna sección. Ya se abre completa.
* **Fuera de una partida, el botón Xbox solo abre la Game Bar:** Con Big Picture delante o sin ningún juego abierto, pulsar el botón Xbox también hacía saltar el Inicio del tema, y con un juego abierto podía acabar en una pantalla negra de carga con el juego escondido detrás. Ahora una pulsación abre solo la Game Bar y dos no hacen nada.
* **Dos pulsaciones con un juego recién abierto te llevan al Inicio:** Si abrías un juego desde el tema y pulsabas dos veces el botón Xbox, se quedaba la pantalla negra de carga con el logo del juego durante casi un minuto sin responder al mando. Ahora vas directo al Inicio con el juego abierto, también si pulsas mientras se está cargando.

### English

* **The desktop app opens properly again:** On Windows, opening Panel de Control outside Game Bar showed only the device name and no sections. It now opens in full.
* **Outside a game, the Xbox button only opens Game Bar:** With Big Picture in front or no game open, pressing the Xbox button also jumped to the theme's Home, and with a game open it could end on a black loading screen with the game hidden behind it. Now one press opens just Game Bar and two do nothing.
* **Two presses right after opening a game take you Home:** If you opened a game from the theme and pressed the Xbox button twice, the black loading screen with the game's logo stayed for almost a minute and ignored the controller. Now you go straight Home with the game still open, also if you press while it is loading.

### Italiano

* **L'app desktop si apre di nuovo bene:** Su Windows, aprendo Panel de Control fuori dalla Game Bar si vedeva solo il nome del dispositivo, senza nessuna sezione. Ora si apre completa.
* **Fuori da una partita, il tasto Xbox apre solo la Game Bar:** Con Big Picture davanti o senza nessun gioco aperto, premere il tasto Xbox faceva saltare anche la Home del tema, e con un gioco aperto si poteva finire su una schermata nera di caricamento con il gioco nascosto dietro. Ora una pressione apre solo la Game Bar e due non fanno nulla.
* **Due pressioni con un gioco appena aperto ti portano alla Home:** Se aprivi un gioco dal tema e premevi due volte il tasto Xbox, la schermata nera di caricamento con il logo del gioco restava quasi un minuto senza rispondere al controller. Ora vai dritto alla Home con il gioco aperto, anche se premi mentre si sta caricando.

### Deutsch

* **Die Desktop-App öffnet sich wieder richtig:** Unter Windows zeigte Panel de Control außerhalb der Game Bar nur den Gerätenamen und keinen Bereich. Jetzt öffnet sie sich vollständig.
* **Außerhalb eines Spiels öffnet die Xbox-Taste nur die Game Bar:** Mit Big Picture im Vordergrund oder ohne offenes Spiel sprang die Xbox-Taste auch zum Home des Themes, und mit offenem Spiel konnte man auf einem schwarzen Ladebildschirm landen, hinter dem das Spiel versteckt war. Jetzt öffnet ein Druck nur die Game Bar und zwei tun nichts.
* **Zwei Drücke direkt nach dem Start eines Spiels bringen dich zum Home:** Wenn du ein Spiel aus dem Theme gestartet und zweimal die Xbox-Taste gedrückt hast, blieb der schwarze Ladebildschirm mit dem Spiellogo fast eine Minute stehen und reagierte nicht auf den Controller. Jetzt landest du direkt im Home und das Spiel bleibt offen, auch wenn du während des Ladens drückst.

### Português (Brasil)

* **O app de desktop volta a abrir direito:** No Windows, ao abrir o Panel de Control fora da Game Bar aparecia só o nome do aparelho, sem nenhuma seção. Agora ele abre completo.
* **Fora de uma partida, o botão Xbox só abre a Game Bar:** Com o Big Picture na frente ou sem nenhum jogo aberto, apertar o botão Xbox também pulava para o Início do tema, e com um jogo aberto dava para cair numa tela preta de carregamento com o jogo escondido atrás. Agora um toque abre só a Game Bar e dois não fazem nada.
* **Dois toques logo depois de abrir um jogo te levam ao Início:** Se você abria um jogo pelo tema e apertava o botão Xbox duas vezes, a tela preta de carregamento com o logo do jogo ficava quase um minuto sem responder ao controle. Agora você vai direto ao Início com o jogo aberto, também se apertar enquanto ele carrega.

### Français

* **L'application de bureau s'ouvre de nouveau correctement :** Sous Windows, en ouvrant Panel de Control hors de la Game Bar, on ne voyait que le nom de l'appareil, sans aucune section. Elle s'ouvre maintenant en entier.
* **Hors d'une partie, le bouton Xbox ouvre seulement la Game Bar :** Avec Big Picture au premier plan ou sans jeu ouvert, appuyer sur le bouton Xbox faisait aussi apparaître l'Accueil du thème, et avec un jeu ouvert on pouvait tomber sur un écran noir de chargement avec le jeu caché derrière. Maintenant un appui ouvre seulement la Game Bar et deux ne font rien.
* **Deux appuis juste après avoir lancé un jeu t'amènent à l'Accueil :** Si tu lançais un jeu depuis le thème et appuyais deux fois sur le bouton Xbox, l'écran noir de chargement avec le logo du jeu restait presque une minute sans réagir à la manette. Maintenant tu vas directement à l'Accueil avec le jeu ouvert, même si tu appuies pendant le chargement.

## [0.91.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.90.0...panel-de-control-v0.91.0) (2026-11-17)


### Español

* **La Game Bar ya se puede usar en mitad de una partida:** En Windows, con un juego abierto, el botón Xbox abría la Game Bar pero Big Picture se ponía encima con el Inicio del tema, y no había forma de tocar el TDP ni el widget de Panel de Control. Ahora una pulsación abre solo la Game Bar y el juego sigue a la vista.
* **Dos pulsaciones te llevan al Inicio sin cerrar el juego:** Pulsa el botón Xbox dos veces seguidas durante la partida y vas al Inicio del tema con el juego abierto. El widget de Panel de Control tiene también un botón nuevo, Ir al Inicio de Steam, que hace lo mismo.
* **Al reanudar vuelves al juego:** Desde el Inicio del tema, Reanudar pone el juego otra vez delante, también si lo abriste desde otro lanzador como Ubisoft, EA o Rockstar.
* **El sonido del juego se corta en el Inicio:** Los temas que silencian el juego mientras estás en el Inicio no conseguían hacerlo en Windows. Ahora el juego se calla al ir al Inicio y vuelve a sonar al reanudar.

### English

* **Game Bar now works in the middle of a game:** On Windows, with a game open, the Xbox button opened Game Bar but Big Picture jumped on top with the theme's Home, so there was no way to reach TDP or the Panel de Control widget. Now one press opens just Game Bar and the game stays in view.
* **Two presses take you Home without closing the game:** Press the Xbox button twice in a row while playing and you land on the theme's Home with the game still open. The Panel de Control widget also has a new Go to Steam Home button that does the same.
* **Resume takes you back to the game:** From the theme's Home, Resume brings the game to the front again, also when you started it from another launcher like Ubisoft, EA or Rockstar.
* **Game sound stops on Home:** Themes that silence the game while you're on Home couldn't do it on Windows. Now the game goes quiet when you go Home and plays again when you resume.

### Italiano

* **La Game Bar ora funziona a metà partita:** Su Windows, con un gioco aperto, il tasto Xbox apriva la Game Bar ma Big Picture si metteva sopra con la Home del tema, e non c'era modo di toccare il TDP né il widget di Panel de Control. Ora una pressione apre solo la Game Bar e il gioco resta in vista.
* **Due pressioni ti portano alla Home senza chiudere il gioco:** Premi il tasto Xbox due volte di seguito durante la partita e arrivi alla Home del tema con il gioco ancora aperto. Il widget di Panel de Control ha anche un nuovo pulsante, Vai alla Home di Steam, che fa lo stesso.
* **Riprendendo torni al gioco:** Dalla Home del tema, Riprendi rimette il gioco in primo piano, anche se l'hai avviato da un altro launcher come Ubisoft, EA o Rockstar.
* **L'audio del gioco si ferma sulla Home:** I temi che silenziano il gioco mentre sei sulla Home non ci riuscivano su Windows. Ora il gioco tace quando vai alla Home e torna a suonare quando riprendi.

### Deutsch

* **Die Game Bar funktioniert jetzt mitten im Spiel:** Unter Windows öffnete die Xbox-Taste bei laufendem Spiel zwar die Game Bar, aber Big Picture legte sich mit der Startseite des Themes darüber, sodass TDP und das Widget von Panel de Control nicht erreichbar waren. Jetzt öffnet ein Druck nur die Game Bar und das Spiel bleibt sichtbar.
* **Zweimal drücken bringt dich zur Startseite, ohne das Spiel zu schließen:** Drück im Spiel zweimal hintereinander die Xbox-Taste und du landest auf der Startseite des Themes, während das Spiel offen bleibt. Das Widget von Panel de Control hat dafür auch eine neue Schaltfläche, Zur Steam-Startseite.
* **Fortsetzen bringt dich zurück ins Spiel:** Auf der Startseite des Themes holt Fortsetzen das Spiel wieder nach vorne, auch wenn du es über einen anderen Launcher wie Ubisoft, EA oder Rockstar gestartet hast.
* **Der Spielton verstummt auf der Startseite:** Themes, die das Spiel auf der Startseite stummschalten, schafften das unter Windows nicht. Jetzt wird das Spiel auf der Startseite still und ist beim Fortsetzen wieder zu hören.

### Português (Brasil)

* **A Game Bar agora funciona no meio da partida:** No Windows, com um jogo aberto, o botão Xbox abria a Game Bar, mas o Big Picture ficava por cima com o Início do tema e não dava para mexer no TDP nem no widget do Panel de Control. Agora um toque abre só a Game Bar e o jogo continua à vista.
* **Dois toques te levam ao Início sem fechar o jogo:** Aperte o botão Xbox duas vezes seguidas durante a partida e você vai para o Início do tema com o jogo ainda aberto. O widget do Panel de Control também tem um botão novo, Ir para o Início do Steam, que faz o mesmo.
* **Ao retomar você volta ao jogo:** No Início do tema, Retomar traz o jogo de volta para a frente, também quando você o abriu por outro launcher, como Ubisoft, EA ou Rockstar.
* **O som do jogo para no Início:** Os temas que silenciam o jogo enquanto você está no Início não conseguiam fazer isso no Windows. Agora o jogo fica em silêncio ao ir para o Início e volta a tocar ao retomar.

### Français

* **La Game Bar fonctionne maintenant en pleine partie :** Sous Windows, avec un jeu ouvert, le bouton Xbox ouvrait la Game Bar mais Big Picture passait par-dessus avec l'accueil du thème, et impossible d'atteindre le TDP ou le widget de Panel de Control. Maintenant, un appui ouvre seulement la Game Bar et le jeu reste visible.
* **Deux appuis vous mènent à l'accueil sans fermer le jeu :** Appuyez deux fois de suite sur le bouton Xbox en jeu et vous arrivez sur l'accueil du thème avec le jeu toujours ouvert. Le widget de Panel de Control a aussi un nouveau bouton, Aller à l'accueil de Steam, qui fait la même chose.
* **Reprendre vous ramène au jeu :** Depuis l'accueil du thème, Reprendre remet le jeu au premier plan, même si vous l'avez lancé depuis un autre lanceur comme Ubisoft, EA ou Rockstar.
* **Le son du jeu se coupe sur l'accueil :** Les thèmes qui coupent le son du jeu pendant que vous êtes sur l'accueil n'y arrivaient pas sous Windows. Maintenant, le jeu se tait quand vous allez à l'accueil et se fait entendre de nouveau quand vous reprenez.

## [0.90.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.89.3...panel-de-control-v0.90.0) (2026-11-16)


### Español

* **Los dos ventiladores de la ROG Ally, por separado:** En la familia ROG Ally, el editor de curva tiene ahora «Juntos» y «Por separado». Por separado, cada ventilador sigue su propia curva, con los preajustes aplicados a los dos. Si vuelves a «Juntos», recuperas tu curva de siempre. En las consolas con un solo ventilador no cambia nada.
* **HUD distinto para cada juego:** El HUD tiene las mismas pestañas Global y Juego que la potencia o los ventiladores. Puedes dejarlo apagado para todos y encendido solo en un juego, o al revés, y se aplica solo al abrirlo. En Parámetros verás qué juegos tienen su propio HUD.
* **El aviso de control del TDP se puede ocultar:** La tarjeta que avisa de que Steam también puede gestionar la potencia tiene «No volver a mostrar», y devolver el control a Steam sigue a mano dentro de la sección. Si Steam es quien controla el TDP, la sección lo dice claramente y te deja recuperarlo con un toque.
* **El TDP, también en tus menús personalizados:** Hay un bloque nuevo que solo trae el control de vatios, para ponerlo en cualquier menú personalizado.
* **Generación de frames de Lossless Scaling más fácil de ajustar:** La calidad de generación mantiene sus opciones de siempre y añade Manual, con un deslizador que va de más rendimiento a más calidad.
* **FSR 4 funciona en Arknights: Endfield:** Antes OptiScaler se instalaba en la carpeta equivocada y el juego no lo cargaba. Ahora Panel de Control lo coloca junto al juego y lo abre en DirectX 11, que es como FSR 4 funciona en Linux. Solo tienes que elegir DLSS en los ajustes gráficos del juego; la tarjeta te lo recuerda.
* **Panel de Control avisa si FSR 4 no llega a usarse:** Cuando un juego no puede usar FSR 4 y cambia a FSR 2, la tarjeta y la etiqueta del juego lo dicen, en lugar de seguir mostrando FSR 4.
* **Escaladores más fiables:** Panel de Control ya no confunde el programa antitrampas con el juego al elegir dónde instalar, sigue las indicaciones de DirectX 12 de cada juego y la etiqueta del juego se actualiza en cuanto termina una instalación.
* **El Modo Descarga se apaga solo al terminar:** Cuando acaba la descarga de Steam que empezó con el modo activo, la consola vuelve a tu potencia normal sin que tengas que tocarla.
* **El TDP de las Legion no desaparece con poca batería:** En la Legion Go 2 con la batería baja, el firmware bloquea la potencia y Panel de Control mostraba el TDP como no disponible. Ahora sigue disponible y lo aplica en cuanto el firmware lo permite.
* **La Legion Go S ya no se queda congelada:** Leer el límite de carga podía tardar unos segundos en la Go S y dejaba Panel de Control sin responder. Ahora esa lectura va aparte y no afecta a nada más.
* **El límite de carga ya no se deshace solo:** Un cambio confirmado del límite de carga ya no vuelve al valor anterior por una lectura atrasada.
* **La MSI Claw A8 recupera el TDP tras reiniciar Decky:** Panel de Control vuelve a controlar la potencia sin perder los valores originales de la consola.
* **La CPU vuelve a su velocidad máxima al salir del Modo Eco:** Si al salir la CPU se quedaba limitada, Panel de Control lo detecta y lo corrige sin reiniciar. Al volver de la suspensión, los núcleos y el SMT se respetan como los dejaste.
* **Más radios funcionan en Ambiente:** Las emisoras que solo emiten por http ya suenan, también al cambiar de una emisora a otra mientras suena música.
* **Tus listas de música, también:** Ambiente lee las listas .m3u y .m3u8 de las carpetas que elijas.
* **El reproductor lateral ya no tapa el teclado:** Se oculta mientras escribes con el teclado de Steam y vuelve después.
* **Puedes volver a tu fondo:** Si eliges el fondo de un tema, ahora puedes recuperar el tuyo cuando quieras. Los temas compatibles reciben también la imagen del juego seleccionado.
* **Tus variables de lanzamiento, a la vista:** Las variables personalizadas aparecen en el editor de cada juego sin tener que desplegar Avanzado.
* **El limpiador deja elegir tus Proton personalizados:** Aunque falle la lectura de algún juego que no tiene nada que ver, los Proton que no usa ningún juego se pueden seleccionar.
* **Los temas avisan si falta reiniciar Decky:** Si tras actualizar Panel de Control los temas no aparecen porque Decky sigue con la versión anterior cargada, verás un aviso para reiniciarlo con un toque.
* **El HUD horizontal ya no se mueve:** Los valores de Panel de Control ocupan siempre el mismo espacio, así que la fila no baila cuando un número gana una cifra.
* **Editar la curva del ventilador gasta menos:** El editor ya no hace trabajar a la gráfica sin parar mientras está abierto, y las curvas manuales se conservan al cambiar de modo.
* **El ecualizador ya no te cambia el volumen:** Al desactivarlo, el volumen del sistema deja de volver al valor anterior, y el balance ya no pega un salto.
* **Tu reporte no se pierde al pulsar Intro:** Al escribir un reporte con el teclado virtual, Intro ya no lo cancela.
* **El ventilador de la PS5 muestra su porcentaje:** Se ve el porcentaje real en lugar de unas revoluciones inventadas.

### English

* **The ROG Ally's two fans, separately:** On the ROG Ally family, the curve editor now offers Joined and Split. Split gives each fan its own curve, with presets applied to both. Going back to Joined restores your usual curve. Nothing changes on single-fan devices.
* **A different HUD for each game:** The HUD has the same Global and Game tabs as power or fans. You can keep it off everywhere and on in one game, or the other way round, and it applies on its own when the game opens. Launch options show which games have their own HUD.
* **The TDP control notice can be hidden:** The card warning that Steam can also manage power has «Don't show again», and giving control back to Steam is still at hand inside the section. When Steam is the one controlling TDP, the section says so clearly and lets you take it back with one tap.
* **TDP in your custom menus too:** A new block holds just the watts control, so you can place it in any custom menu.
* **Lossless Scaling frame generation is easier to tune:** Generation quality keeps its usual options and adds Manual, with a slider that goes from more performance to more quality.
* **FSR 4 works in Arknights: Endfield:** OptiScaler used to be installed in the wrong folder and the game never loaded it. Panel de Control now places it next to the game and launches it in DirectX 11, which is how FSR 4 works on Linux. Just pick DLSS in the game's graphics settings; the card reminds you.
* **Panel de Control tells you when FSR 4 is not used:** When a game cannot use FSR 4 and switches to FSR 2, the card and the game label say so instead of still showing FSR 4.
* **More reliable upscalers:** Panel de Control no longer mistakes the anti-cheat program for the game when choosing where to install, follows each game's DirectX 12 notes, and the game label updates as soon as an install finishes.
* **Download mode turns itself off when done:** When the Steam download that started with the mode on finishes, the console goes back to your normal power without you touching it.
* **Legion TDP no longer disappears on low battery:** On the Legion Go 2 with a low battery, the firmware locks power and Panel de Control showed TDP as unavailable. It now stays available and applies as soon as the firmware allows it.
* **The Legion Go S no longer freezes:** Reading the charge limit could take a few seconds on the Go S and left Panel de Control unresponsive. That read now runs on its own and does not hold anything else up.
* **The charge limit no longer undoes itself:** A confirmed charge limit change no longer goes back to the previous value because of a late reading.
* **MSI Claw A8 gets TDP back after restarting Decky:** Panel de Control takes power control again without losing the console's original values.
* **The CPU gets back to full speed after Eco mode:** If the CPU stayed capped after leaving, Panel de Control spots it and fixes it without a reboot. After waking from sleep, cores and SMT stay as you left them.
* **More radios work in Ambient:** Stations that only stream over http now play, also when switching from one station to another while music is playing.
* **Your playlists too:** Ambient reads .m3u and .m3u8 lists from the folders you choose.
* **The side player no longer covers the keyboard:** It hides while you type with Steam's keyboard and comes back afterwards.
* **You can go back to your background:** If you pick a theme's background, you can now get yours back whenever you want. Compatible themes also receive the selected game's artwork.
* **Your launch variables, in sight:** Custom variables show up in each game's editor without unfolding Advanced.
* **The cleaner lets you select your custom Protons:** Even if reading some unrelated game fails, Protons that no game uses can be selected.
* **Themes tell you when Decky needs a restart:** If themes do not show up after updating Panel de Control because Decky still has the old version loaded, you get a notice to restart it with one tap.
* **The horizontal HUD stops shifting:** Panel de Control values always take the same space, so the row no longer jumps when a number gains a digit.
* **Editing the fan curve uses less power:** The editor no longer keeps the GPU busy while it is open, and manual curves are kept when switching modes.
* **The equalizer no longer changes your volume:** Turning it off stops the system volume from jumping back, and balance no longer spikes.
* **Your report is not lost when you press Enter:** When writing a report with the virtual keyboard, Enter no longer cancels it.
* **The PS5 fan shows its percentage:** You see the real percentage instead of made-up RPM.

### Italiano

* **Le due ventole della ROG Ally, separate:** Sulla famiglia ROG Ally, l'editor della curva offre ora «Insieme» e «Separate». Separate dà a ogni ventola la sua curva, con i preset applicati a entrambe. Tornando a Insieme ritrovi la curva di sempre. Nulla cambia sulle console con una sola ventola.
* **Un HUD diverso per ogni gioco:** L'HUD ha le stesse schede Globale e Gioco della potenza o delle ventole. Puoi tenerlo spento ovunque e acceso in un solo gioco, o il contrario, e si applica da solo quando il gioco si apre. Nei parametri vedi quali giochi hanno un HUD proprio.
* **L'avviso sul controllo del TDP si può nascondere:** La scheda che avvisa che anche Steam può gestire la potenza ha «Non mostrare più», e restituire il controllo a Steam resta a portata di mano nella sezione. Quando è Steam a controllare il TDP, la sezione lo dice chiaramente e ti permette di riprenderlo con un tocco.
* **Il TDP anche nei menu personalizzati:** Un nuovo blocco contiene solo il controllo dei watt, da mettere in qualsiasi menu personalizzato.
* **La generazione di frame di Lossless Scaling si regola più facilmente:** La qualità di generazione mantiene le opzioni di sempre e aggiunge Manuale, con un cursore che va da più prestazioni a più qualità.
* **FSR 4 funziona in Arknights: Endfield:** Prima OptiScaler veniva installato nella cartella sbagliata e il gioco non lo caricava. Ora Panel de Control lo mette accanto al gioco e lo avvia in DirectX 11, che è il modo in cui FSR 4 funziona su Linux. Basta scegliere DLSS nelle impostazioni grafiche del gioco; la scheda te lo ricorda.
* **Panel de Control avvisa se FSR 4 non viene usato:** Quando un gioco non può usare FSR 4 e passa a FSR 2, la scheda e l'etichetta del gioco lo indicano invece di mostrare ancora FSR 4.
* **Upscaler più affidabili:** Panel de Control non scambia più il programma anti-cheat per il gioco quando sceglie dove installare, segue le indicazioni DirectX 12 di ogni gioco e l'etichetta del gioco si aggiorna appena finisce un'installazione.
* **La modalità Download si spegne da sola alla fine:** Quando termina il download di Steam iniziato con la modalità attiva, la console torna alla potenza normale senza che tu debba toccarla.
* **Il TDP delle Legion non sparisce con la batteria scarica:** Sulla Legion Go 2 con batteria bassa il firmware blocca la potenza e Panel de Control mostrava il TDP come non disponibile. Ora resta disponibile e si applica appena il firmware lo permette.
* **La Legion Go S non si blocca più:** Leggere il limite di carica poteva richiedere qualche secondo sulla Go S e lasciava Panel de Control senza risposta. Ora quella lettura va per conto suo e non blocca nient'altro.
* **Il limite di carica non si annulla più da solo:** Una modifica confermata del limite di carica non torna più al valore precedente per una lettura in ritardo.
* **La MSI Claw A8 recupera il TDP dopo il riavvio di Decky:** Panel de Control riprende il controllo della potenza senza perdere i valori originali della console.
* **La CPU torna alla velocità massima dopo la modalità Eco:** Se all'uscita la CPU restava limitata, Panel de Control se ne accorge e la sistema senza riavviare. Dopo la sospensione, core e SMT restano come li avevi lasciati.
* **Più radio funzionano in Ambiente:** Le emittenti che trasmettono solo via http ora suonano, anche passando da un'emittente all'altra mentre c'è musica.
* **Anche le tue playlist:** Ambiente legge le liste .m3u e .m3u8 dalle cartelle che scegli.
* **Il lettore laterale non copre più la tastiera:** Si nasconde mentre scrivi con la tastiera di Steam e poi ricompare.
* **Puoi tornare al tuo sfondo:** Se scegli lo sfondo di un tema, ora puoi riavere il tuo quando vuoi. I temi compatibili ricevono anche l'immagine del gioco selezionato.
* **Le tue variabili di avvio, in vista:** Le variabili personalizzate compaiono nell'editor di ogni gioco senza dover aprire Avanzate.
* **Il pulitore lascia selezionare i tuoi Proton personalizzati:** Anche se la lettura di un gioco che non c'entra non riesce, i Proton che nessun gioco usa si possono selezionare.
* **I temi avvisano se serve riavviare Decky:** Se dopo l'aggiornamento di Panel de Control i temi non compaiono perché Decky ha ancora caricata la versione precedente, vedrai un avviso per riavviarlo con un tocco.
* **L'HUD orizzontale non si sposta più:** I valori di Panel de Control occupano sempre lo stesso spazio, così la riga non balla quando un numero guadagna una cifra.
* **Modificare la curva della ventola consuma meno:** L'editor non tiene più occupata la GPU mentre è aperto, e le curve manuali restano quando cambi modalità.
* **L'equalizzatore non ti cambia più il volume:** Disattivandolo, il volume di sistema non torna più al valore precedente e il bilanciamento non ha più sbalzi.
* **Il tuo report non si perde premendo Invio:** Scrivendo un report con la tastiera virtuale, Invio non lo annulla più.
* **La ventola della PS5 mostra la sua percentuale:** Vedi la percentuale reale invece di giri inventati.

### Deutsch

* **Die zwei Lüfter der ROG Ally, getrennt:** In der ROG-Ally-Familie bietet der Kurveneditor jetzt «Gemeinsam» und «Getrennt». Getrennt bekommt jeder Lüfter seine eigene Kurve, Voreinstellungen gelten für beide. Zurück auf Gemeinsam bekommst du deine gewohnte Kurve wieder. Auf Geräten mit nur einem Lüfter ändert sich nichts.
* **Ein eigenes HUD für jedes Spiel:** Das HUD hat dieselben Tabs Global und Spiel wie Leistung oder Lüfter. Du kannst es überall aus und nur in einem Spiel an lassen oder umgekehrt, und es greift von selbst, sobald das Spiel startet. In den Startoptionen siehst du, welche Spiele ein eigenes HUD haben.
* **Der Hinweis zur TDP-Steuerung lässt sich ausblenden:** Die Karte, die darauf hinweist, dass auch Steam die Leistung verwalten kann, hat «Nicht mehr anzeigen», und die Steuerung an Steam zurückzugeben bleibt im Abschnitt griffbereit. Wenn Steam die TDP steuert, sagt der Abschnitt das klar und du holst sie dir mit einem Tippen zurück.
* **TDP auch in deinen eigenen Menüs:** Ein neuer Baustein enthält nur die Watt-Steuerung, damit du ihn in jedes eigene Menü setzen kannst.
* **Die Bildgenerierung von Lossless Scaling lässt sich leichter einstellen:** Die Generierungsqualität behält ihre gewohnten Optionen und bekommt Manuell dazu, mit einem Regler von mehr Leistung bis mehr Qualität.
* **FSR 4 funktioniert in Arknights: Endfield:** Bisher wurde OptiScaler in den falschen Ordner installiert und das Spiel hat es nie geladen. Panel de Control legt es jetzt neben das Spiel und startet es in DirectX 11, so funktioniert FSR 4 unter Linux. Wähle einfach DLSS in den Grafikeinstellungen des Spiels; die Karte erinnert dich daran.
* **Panel de Control sagt dir, wenn FSR 4 nicht genutzt wird:** Wenn ein Spiel FSR 4 nicht nutzen kann und zu FSR 2 wechselt, zeigen Karte und Spielbeschriftung das an, statt weiter FSR 4 anzuzeigen.
* **Zuverlässigere Upscaler:** Panel de Control verwechselt das Anti-Cheat-Programm nicht mehr mit dem Spiel, wenn es den Installationsort wählt, folgt den DirectX-12-Hinweisen jedes Spiels, und die Spielbeschriftung aktualisiert sich, sobald eine Installation fertig ist.
* **Der Download-Modus schaltet sich nach dem Download selbst ab:** Wenn der Steam-Download, der mit aktivem Modus begonnen hat, fertig ist, kehrt die Konsole zu deiner normalen Leistung zurück, ohne dass du etwas tun musst.
* **Die TDP der Legion verschwindet bei wenig Akku nicht mehr:** Auf der Legion Go 2 sperrt die Firmware bei niedrigem Akkustand die Leistung, und Panel de Control zeigte die TDP als nicht verfügbar. Jetzt bleibt sie verfügbar und wird angewendet, sobald die Firmware es zulässt.
* **Die Legion Go S friert nicht mehr ein:** Das Auslesen des Ladelimits konnte auf der Go S einige Sekunden dauern und ließ Panel de Control hängen. Jetzt läuft das getrennt und hält nichts anderes auf.
* **Das Ladelimit macht sich nicht mehr selbst rückgängig:** Eine bestätigte Änderung des Ladelimits springt nicht mehr wegen einer verspäteten Messung auf den alten Wert zurück.
* **Die MSI Claw A8 bekommt die TDP nach einem Decky-Neustart zurück:** Panel de Control übernimmt die Leistungssteuerung wieder, ohne die ursprünglichen Werte der Konsole zu verlieren.
* **Die CPU kommt nach dem Eco-Modus wieder auf volle Geschwindigkeit:** Blieb die CPU nach dem Verlassen begrenzt, erkennt Panel de Control das und behebt es ohne Neustart. Nach dem Aufwachen aus dem Ruhezustand bleiben Kerne und SMT so, wie du sie eingestellt hast.
* **Mehr Radiosender funktionieren in Ambient:** Sender, die nur über http streamen, spielen jetzt, auch wenn du bei laufender Musik von einem Sender zum anderen wechselst.
* **Auch deine Playlists:** Ambient liest .m3u- und .m3u8-Listen aus den Ordnern, die du auswählst.
* **Der seitliche Player verdeckt die Tastatur nicht mehr:** Er blendet sich aus, während du mit der Steam-Tastatur schreibst, und kommt danach zurück.
* **Du kannst zu deinem Hintergrund zurück:** Wenn du den Hintergrund eines Themes wählst, bekommst du deinen jetzt jederzeit zurück. Kompatible Themes erhalten außerdem das Bild des ausgewählten Spiels.
* **Deine Startvariablen im Blick:** Eigene Variablen erscheinen im Editor jedes Spiels, ohne Erweitert aufklappen zu müssen.
* **Der Aufräumer lässt deine eigenen Protons auswählen:** Auch wenn das Auslesen eines unbeteiligten Spiels fehlschlägt, lassen sich Protons, die kein Spiel nutzt, auswählen.
* **Themes melden, wenn Decky neu gestartet werden muss:** Erscheinen nach einem Update von Panel de Control keine Themes, weil Decky noch die alte Version geladen hat, siehst du einen Hinweis, um es mit einem Tippen neu zu starten.
* **Das horizontale HUD verrutscht nicht mehr:** Werte von Panel de Control nehmen immer gleich viel Platz ein, damit die Zeile nicht springt, wenn eine Zahl eine Stelle dazubekommt.
* **Die Lüfterkurve zu bearbeiten kostet weniger:** Der Editor beschäftigt die GPU nicht mehr dauernd, solange er offen ist, und manuelle Kurven bleiben beim Moduswechsel erhalten.
* **Der Equalizer verändert deine Lautstärke nicht mehr:** Beim Ausschalten springt die Systemlautstärke nicht mehr zurück, und die Balance macht keinen Sprung mehr.
* **Dein Bericht geht beim Drücken von Enter nicht verloren:** Wenn du einen Bericht mit der Bildschirmtastatur schreibst, bricht Enter ihn nicht mehr ab.
* **Der PS5-Lüfter zeigt seinen Prozentwert:** Du siehst den echten Prozentwert statt erfundener Drehzahlen.

### Português (Brasil)

* **As duas ventoinhas do ROG Ally, separadas:** Na família ROG Ally, o editor de curva agora oferece «Juntas» e «Separadas». Separadas, cada ventoinha segue a sua própria curva, com as predefinições aplicadas às duas. Voltando para Juntas, você recupera a curva de sempre. Nada muda nos aparelhos com uma só ventoinha.
* **Um HUD diferente para cada jogo:** O HUD tem as mesmas abas Global e Jogo da potência ou das ventoinhas. Você pode deixá-lo desligado em tudo e ligado em um jogo só, ou o contrário, e ele é aplicado sozinho quando o jogo abre. Nos parâmetros você vê quais jogos têm HUD próprio.
* **O aviso de controle do TDP pode ser ocultado:** O cartão que avisa que o Steam também pode gerenciar a potência tem «Não mostrar de novo», e devolver o controle ao Steam continua à mão dentro da seção. Quando é o Steam que controla o TDP, a seção diz isso claramente e deixa você recuperá-lo com um toque.
* **O TDP também nos seus menus personalizados:** Um bloco novo traz só o controle de watts, para colocar em qualquer menu personalizado.
* **A geração de quadros do Lossless Scaling ficou mais fácil de ajustar:** A qualidade de geração mantém as opções de sempre e ganha Manual, com um controle deslizante que vai de mais desempenho a mais qualidade.
* **O FSR 4 funciona em Arknights: Endfield:** Antes o OptiScaler era instalado na pasta errada e o jogo nunca o carregava. Agora o Panel de Control coloca ele junto do jogo e o abre em DirectX 11, que é como o FSR 4 funciona no Linux. É só escolher DLSS nas configurações gráficas do jogo; o cartão lembra você disso.
* **O Panel de Control avisa quando o FSR 4 não é usado:** Quando um jogo não consegue usar o FSR 4 e muda para o FSR 2, o cartão e a etiqueta do jogo mostram isso em vez de continuar exibindo FSR 4.
* **Escaladores mais confiáveis:** O Panel de Control não confunde mais o programa antitrapaça com o jogo ao escolher onde instalar, segue as indicações de DirectX 12 de cada jogo, e a etiqueta do jogo é atualizada assim que uma instalação termina.
* **O Modo Download desliga sozinho no final:** Quando o download do Steam que começou com o modo ativo termina, o console volta para a sua potência normal sem você precisar mexer.
* **O TDP dos Legion não some com pouca bateria:** No Legion Go 2 com a bateria baixa, o firmware trava a potência e o Panel de Control mostrava o TDP como indisponível. Agora ele continua disponível e é aplicado assim que o firmware deixa.
* **O Legion Go S não trava mais:** Ler o limite de carga podia levar alguns segundos no Go S e deixava o Panel de Control sem responder. Agora essa leitura roda à parte e não segura mais nada.
* **O limite de carga não se desfaz sozinho:** Uma mudança confirmada no limite de carga não volta mais ao valor anterior por causa de uma leitura atrasada.
* **O MSI Claw A8 recupera o TDP depois de reiniciar o Decky:** O Panel de Control volta a controlar a potência sem perder os valores originais do console.
* **A CPU volta à velocidade máxima ao sair do Modo Eco:** Se a CPU ficava limitada ao sair, o Panel de Control percebe e corrige sem reiniciar. Ao voltar da suspensão, os núcleos e o SMT ficam como você deixou.
* **Mais rádios funcionam no Ambiente:** As emissoras que só transmitem por http agora tocam, também ao trocar de uma emissora para outra com música tocando.
* **Suas playlists também:** O Ambiente lê as listas .m3u e .m3u8 das pastas que você escolher.
* **O player lateral não cobre mais o teclado:** Ele se esconde enquanto você digita com o teclado do Steam e volta depois.
* **Você pode voltar para o seu fundo:** Se escolher o fundo de um tema, agora pode recuperar o seu quando quiser. Os temas compatíveis também recebem a imagem do jogo selecionado.
* **Suas variáveis de inicialização, à vista:** As variáveis personalizadas aparecem no editor de cada jogo sem precisar abrir Avançado.
* **O limpador deixa escolher seus Proton personalizados:** Mesmo que a leitura de algum jogo que não tem nada a ver falhe, os Proton que nenhum jogo usa podem ser selecionados.
* **Os temas avisam quando falta reiniciar o Decky:** Se depois de atualizar o Panel de Control os temas não aparecem porque o Decky ainda está com a versão antiga carregada, você vê um aviso para reiniciá-lo com um toque.
* **O HUD horizontal não se mexe mais:** Os valores do Panel de Control ocupam sempre o mesmo espaço, então a linha não pula quando um número ganha um dígito.
* **Editar a curva da ventoinha gasta menos:** O editor não deixa mais a GPU trabalhando sem parar enquanto está aberto, e as curvas manuais são mantidas ao trocar de modo.
* **O equalizador não muda mais o seu volume:** Ao desligá-lo, o volume do sistema não volta mais ao valor anterior, e o balanço não dá mais salto.
* **Seu relatório não se perde ao apertar Enter:** Ao escrever um relatório com o teclado virtual, o Enter não o cancela mais.
* **A ventoinha do PS5 mostra a sua porcentagem:** Você vê a porcentagem real em vez de rotações inventadas.

### Français

* **Les deux ventilateurs de la ROG Ally, séparément :** Sur la famille ROG Ally, l'éditeur de courbe propose maintenant « Ensemble » et « Séparément ». Séparément, chaque ventilateur suit sa propre courbe, avec les préréglages appliqués aux deux. En revenant à Ensemble, vous retrouvez votre courbe habituelle. Rien ne change sur les appareils à un seul ventilateur.
* **Un HUD différent pour chaque jeu :** Le HUD a les mêmes onglets Global et Jeu que la puissance ou les ventilateurs. Vous pouvez le laisser éteint partout et allumé dans un seul jeu, ou l'inverse, et il s'applique tout seul à l'ouverture du jeu. Dans les paramètres, vous voyez quels jeux ont leur propre HUD.
* **L'avis sur le contrôle du TDP peut être masqué :** La carte qui prévient que Steam peut aussi gérer la puissance a « Ne plus afficher », et rendre le contrôle à Steam reste sous la main dans la section. Quand c'est Steam qui contrôle le TDP, la section le dit clairement et vous permet de le reprendre d'un geste.
* **Le TDP aussi dans vos menus personnalisés :** Un nouveau bloc ne contient que le réglage des watts, à placer dans n'importe quel menu personnalisé.
* **La génération d'images de Lossless Scaling se règle plus facilement :** La qualité de génération garde ses options habituelles et ajoute Manuel, avec un curseur qui va de plus de performances à plus de qualité.
* **FSR 4 fonctionne dans Arknights: Endfield :** Avant, OptiScaler était installé dans le mauvais dossier et le jeu ne le chargeait jamais. Panel de Control le place maintenant à côté du jeu et le lance en DirectX 11, c'est ainsi que FSR 4 fonctionne sous Linux. Il suffit de choisir DLSS dans les réglages graphiques du jeu ; la carte vous le rappelle.
* **Panel de Control vous prévient si FSR 4 n'est pas utilisé :** Quand un jeu ne peut pas utiliser FSR 4 et passe à FSR 2, la carte et l'étiquette du jeu l'indiquent au lieu d'afficher encore FSR 4.
* **Des upscalers plus fiables :** Panel de Control ne confond plus le programme anti-triche avec le jeu au moment de choisir où installer, suit les indications DirectX 12 de chaque jeu, et l'étiquette du jeu se met à jour dès qu'une installation se termine.
* **Le mode Téléchargement s'arrête tout seul à la fin :** Quand le téléchargement Steam lancé avec le mode actif se termine, la console revient à votre puissance normale sans que vous ayez à la toucher.
* **Le TDP des Legion ne disparaît plus avec peu de batterie :** Sur la Legion Go 2 avec une batterie faible, le firmware bloque la puissance et Panel de Control affichait le TDP comme indisponible. Il reste maintenant disponible et s'applique dès que le firmware le permet.
* **La Legion Go S ne se fige plus :** Lire la limite de charge pouvait prendre quelques secondes sur la Go S et laissait Panel de Control sans réponse. Cette lecture se fait maintenant à part et ne bloque plus rien d'autre.
* **La limite de charge ne s'annule plus toute seule :** Un changement confirmé de la limite de charge ne revient plus à la valeur précédente à cause d'une lecture en retard.
* **La MSI Claw A8 retrouve le TDP après un redémarrage de Decky :** Panel de Control reprend le contrôle de la puissance sans perdre les valeurs d'origine de la console.
* **Le processeur retrouve sa vitesse maximale après le mode Éco :** Si le processeur restait bridé à la sortie, Panel de Control le détecte et le corrige sans redémarrer. Au réveil de la mise en veille, les cœurs et le SMT restent comme vous les avez laissés.
* **Plus de radios fonctionnent dans Ambiance :** Les stations qui ne diffusent qu'en http jouent maintenant, aussi quand vous passez d'une station à l'autre pendant que la musique joue.
* **Vos listes de lecture aussi :** Ambiance lit les listes .m3u et .m3u8 des dossiers que vous choisissez.
* **Le lecteur latéral ne cache plus le clavier :** Il se masque pendant que vous tapez avec le clavier de Steam et revient ensuite.
* **Vous pouvez retrouver votre fond :** Si vous choisissez le fond d'un thème, vous pouvez maintenant récupérer le vôtre quand vous voulez. Les thèmes compatibles reçoivent aussi l'image du jeu sélectionné.
* **Vos variables de lancement, bien visibles :** Les variables personnalisées apparaissent dans l'éditeur de chaque jeu sans devoir ouvrir Avancé.
* **Le nettoyeur permet de choisir vos Proton personnalisés :** Même si la lecture d'un jeu sans rapport échoue, les Proton qu'aucun jeu n'utilise peuvent être sélectionnés.
* **Les thèmes préviennent quand Decky doit redémarrer :** Si après une mise à jour de Panel de Control les thèmes n'apparaissent pas parce que Decky a encore l'ancienne version chargée, un avis vous propose de le redémarrer d'un geste.
* **Le HUD horizontal ne bouge plus :** Les valeurs de Panel de Control prennent toujours la même place, la ligne ne saute plus quand un nombre gagne un chiffre.
* **Modifier la courbe du ventilateur consomme moins :** L'éditeur n'occupe plus le GPU en continu tant qu'il est ouvert, et les courbes manuelles sont conservées quand vous changez de mode.
* **L'égaliseur ne change plus votre volume :** En le désactivant, le volume du système ne revient plus à sa valeur précédente et la balance ne fait plus de saut.
* **Votre rapport n'est plus perdu quand vous appuyez sur Entrée :** En écrivant un rapport avec le clavier virtuel, Entrée ne l'annule plus.
* **Le ventilateur de la PS5 affiche son pourcentage :** Vous voyez le pourcentage réel au lieu de tours inventés.

## [0.89.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.89.2...panel-de-control-v0.89.3) (2026-11-14)


### Español

* **Las portadas personalizadas de Duo ya no desaparecen:** Al encender la consola o al volver del modo escritorio, Duo a veces mostraba las portadas normales en lugar de las tuyas hasta que abrías el editor de portadas. Panel de Control ahora las sigue pidiendo hasta que llegan y las vuelve a cargar si hace falta, así que siempre ves las que elegiste.
* **Los reportes ayudan a arreglar antes los fallos de los temas:** Cuando un tema se quedaba en negro o tardaba en mostrar sus portadas, el reporte no lo reflejaba. Ahora incluye los avisos que deja el propio tema, sin datos personales.

### English

* **Duo's custom covers no longer disappear:** After turning the console on or coming back from Desktop Mode, Duo sometimes showed the standard covers instead of yours until you opened the cover editor. Panel de Control now keeps asking for them until they arrive and loads them again when needed, so you always see the ones you picked.
* **Reports help fix theme problems sooner:** When a theme went black or was slow to show its covers, the report did not show it. It now includes the notes the theme itself leaves, with no personal data.

### Italiano

* **Le copertine personalizzate di Duo non scompaiono più:** All'accensione della console o al ritorno dalla modalità desktop, Duo a volte mostrava le copertine normali invece delle tue finché non aprivi l'editor delle copertine. Panel de Control ora continua a richiederle finché non arrivano e le ricarica quando serve, così vedi sempre quelle che hai scelto.
* **I report aiutano a risolvere prima i problemi dei temi:** Quando un tema restava nero o tardava a mostrare le copertine, il report non lo indicava. Ora include le note lasciate dal tema stesso, senza dati personali.

### Deutsch

* **Duos eigene Cover verschwinden nicht mehr:** Nach dem Einschalten der Konsole oder der Rückkehr aus dem Desktopmodus zeigte Duo manchmal die normalen Cover statt deiner eigenen, bis du den Cover-Editor geöffnet hast. Panel de Control fragt sie jetzt so lange an, bis sie da sind, und lädt sie bei Bedarf neu, sodass du immer die siehst, die du ausgewählt hast.
* **Berichte helfen, Probleme mit Themes schneller zu beheben:** Wenn ein Theme schwarz blieb oder seine Cover nur langsam zeigte, stand davon nichts im Bericht. Jetzt enthält er die Hinweise, die das Theme selbst hinterlässt, ohne persönliche Daten.

### Português (Brasil)

* **As capas personalizadas do Duo não somem mais:** Ao ligar o console ou voltar do modo desktop, o Duo às vezes mostrava as capas normais em vez das suas até você abrir o editor de capas. O Panel de Control agora continua pedindo as capas até elas chegarem e as carrega de novo quando precisa, então você sempre vê as que escolheu.
* **Os relatórios ajudam a corrigir antes os problemas dos temas:** Quando um tema ficava preto ou demorava para mostrar as capas, o relatório não mostrava isso. Agora ele inclui os avisos que o próprio tema deixa, sem dados pessoais.

### Français

* **Les jaquettes personnalisées de Duo ne disparaissent plus :** Au démarrage de la console ou au retour du mode bureau, Duo affichait parfois les jaquettes normales au lieu des vôtres jusqu'à ce que vous ouvriez l'éditeur de jaquettes. Panel de Control continue maintenant à les demander jusqu'à ce qu'elles arrivent et les recharge si besoin, pour que vous voyiez toujours celles que vous avez choisies.
* **Les rapports aident à corriger plus vite les problèmes de thèmes :** Quand un thème restait noir ou tardait à afficher ses jaquettes, le rapport ne le montrait pas. Il inclut maintenant les indications laissées par le thème lui-même, sans données personnelles.

## [0.89.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.89.1...panel-de-control-v0.89.2) (2026-11-14)


### Español

* **Los reportes de temas dicen por qué falla la instalación:** Cuando un tema no se podía instalar, el reporte solo decía unsafe_archive. Ahora incluye el motivo exacto y si tienes activado Fondo ampliado en la página de inicio de Steam, para poder arreglar antes los problemas de los temas.

### English

* **Theme reports now say why an install failed:** When a theme could not be installed, the report only said unsafe_archive. It now includes the exact reason and whether Steam's Expanded background is turned on for the Home page, so theme problems can be fixed sooner.

### Italiano

* **I report dei temi dicono perché l'installazione non riesce:** Quando un tema non si poteva installare, il report diceva solo unsafe_archive. Ora include il motivo esatto e se hai attivato lo Sfondo ampliato nella pagina iniziale di Steam, così i problemi dei temi si risolvono prima.

### Deutsch

* **Theme-Berichte nennen den Grund für eine fehlgeschlagene Installation:** Wenn sich ein Theme nicht installieren ließ, stand im Bericht nur unsafe_archive. Jetzt enthält er den genauen Grund und ob in Steam auf der Startseite der erweiterte Hintergrund aktiv ist, damit Probleme mit Themes schneller behoben werden.

### Português (Brasil)

* **Os relatórios de temas dizem por que a instalação falhou:** Quando um tema não podia ser instalado, o relatório só dizia unsafe_archive. Agora ele inclui o motivo exato e se o Fundo ampliado está ativado na página inicial do Steam, para que os problemas dos temas sejam resolvidos mais rápido.

### Français

* **Les rapports de thèmes indiquent pourquoi l'installation a échoué :** Quand un thème ne pouvait pas être installé, le rapport indiquait seulement unsafe_archive. Il inclut maintenant la raison exacte et si l'arrière-plan étendu est activé sur la page d'accueil de Steam, pour que les problèmes de thèmes soient corrigés plus vite.

## [0.89.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.89.0...panel-de-control-v0.89.1) (2026-11-13)


### Español

* **Persona 5 Royal ya escala sin pasos a mano:** Escaladores solo avisaba de que el juego necesita Luma y no se podía activar. Ahora instala Luma y todo lo que necesita por su cuenta: eliges DLSS en los ajustes del juego y Panel de Control aplica FSR 4.1.2 Lite. La escala de renderizado se cambia desde el propio juego.
* **Se prepara el terreno para Loop:** La tarjeta de Loop en Temas ya enseña su propio menú y el modo Escalera, como parte de los preparativos para su lanzamiento.

### English

* **Persona 5 Royal now upscales with no manual steps:** Escaladores only said the game needs Luma and could not turn it on. It now installs Luma and everything it needs by itself: pick DLSS in the game's settings and Panel de Control applies FSR 4.1.2 Lite. The render scale is changed from the game itself.
* **Getting ready for Loop:** Loop's card in Themes now shows its own menu and the Escalera mode, as part of the groundwork for its launch.

### Italiano

* **Persona 5 Royal ora si scala senza passaggi manuali:** Escaladores diceva solo che il gioco ha bisogno di Luma e non si poteva attivare. Ora installa Luma e tutto ciò che serve da solo: scegli DLSS nelle impostazioni del gioco e Panel de Control applica FSR 4.1.2 Lite. La scala di rendering si cambia dal gioco stesso.
* **Si prepara il terreno per Loop:** La scheda di Loop in Temi ora mostra il suo menu e la modalità Escalera, come parte dei preparativi per il suo lancio.

### Deutsch

* **Persona 5 Royal skaliert jetzt ohne Handarbeit:** Escaladores wies nur darauf hin, dass das Spiel Luma braucht, und ließ sich nicht einschalten. Jetzt installiert es Luma und alles Nötige selbst: Wähle DLSS in den Spieleinstellungen und Panel de Control wendet FSR 4.1.2 Lite an. Die Renderskalierung stellst du im Spiel selbst ein.
* **Vorbereitungen für Loop:** Die Karte von Loop unter Themes zeigt jetzt sein eigenes Menü und den Modus Escalera, als Teil der Vorbereitungen für seinen Start.

### Português (Brasil)

* **Persona 5 Royal agora escala sem passos manuais:** O Escaladores só avisava que o jogo precisa do Luma e não dava para ativar. Agora ele instala o Luma e tudo de que precisa sozinho: escolha DLSS nas configurações do jogo e o Panel de Control aplica o FSR 4.1.2 Lite. A escala de renderização é ajustada no próprio jogo.
* **Preparando o terreno para o Loop:** O card do Loop em Temas agora mostra o menu dele e o modo Escalera, como parte dos preparativos para o lançamento.

### Français

* **Persona 5 Royal se met à l'échelle sans étapes manuelles :** Escaladores se contentait d'indiquer que le jeu a besoin de Luma et ne pouvait pas l'activer. Il installe maintenant Luma et tout ce qu'il faut tout seul : choisissez DLSS dans les réglages du jeu et Panel de Control applique FSR 4.1.2 Lite. L'échelle de rendu se règle dans le jeu lui-même.
* **On prépare le terrain pour Loop :** La carte de Loop dans Thèmes montre maintenant son propre menu et le mode Escalera, dans le cadre des préparatifs de son lancement.

## [0.89.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.88.0...panel-de-control-v0.89.0) (2026-11-12)


### Español

* **Panel de Control vuelve a arrancar en Armada:** Tras la última actualización de Armada se quedaba cargando sin fin en el Odin 3, la Pocket Fit, la Retroid Pocket 6 y otras máquinas ARM. Ya carga con normalidad.
* **Se acabaron los cuelgues al despertar con núcleos apagados:** Si tenías núcleos de CPU apagados, algunas máquinas como la Steam Deck LCD, la Legion Go o la GPD Win 5 se quedaban colgadas al volver del reposo y había que forzar el apagado. Ahora todos los núcleos se encienden justo antes de suspender y tu límite vuelve unos segundos después de despertar.
* **Descargas con la pantalla apagada en la Steam Deck:** Panel de Control se peleaba con el modo descarga de Steam, y la Deck podía colgarse o apagarse mientras descargaba con la pantalla apagada. Ahora le deja el control mientras dura la descarga y lo recupera al terminar.
* **El HUD se apaga de verdad:** Al desactivarlo aparecía el HUD completo de Steam con la gráfica de frametime. Ahora desaparece del todo y vuelve como estaba al encenderlo.
* **Valores del HUD siempre al día:** El TDP, el consumo y el ventilador se quedaban congelados si el HUD arrancaba después que Panel de Control. Ahora se vuelve a enganchar solo, y lo que cambia sin parar se refresca cada 10 segundos en lugar de cada 2, lo que quita trabajo al HUD.
* **Batería en el HUD:** Nuevas filas con el consumo de la batería y el tiempo que le queda mientras se descarga. En las MSI Claw con Intel el consumo ya no sale como un guion.
* **Desactivar es desactivar:** Con el control de ventiladores apagado, Panel de Control los devolvía a automático en cada cambio de juego o al despertar, pisando a herramientas como CoolerControl. Ahora los suelta una vez y no vuelve a tocarlos. En los PC de sobremesa, apagar los ventiladores de placa ya detiene la curva.
* **TDP bajo en la ROG Ally:** El firmware de ASUS no acepta menos de 15 W en los picos, así que con 8 W la media se respeta pero hay picos cortos más altos. La sección Potencia ahora lo explica, en vez de parecer que ignora tu límite.
* **Potencia ya no se queda cargando en la Legion Go S:** Con el firmware que tarda en responder, la sección Potencia se quedaba cargando y el arranque pasaba del minuto. Ahora abre con normalidad.
* **MSI Claw:** En las Claw con Intel y en batería ya no sale el aviso de que algo te cambia el TDP: es el límite de batería del propio firmware y ahora se trata como tal. En la Claw A8 vuelven SPPT y FPPT también fuera de Anatase.
* **Legion Go original con ventiladores, límite de carga y M2:** La curva de ventilador y el límite de carga al 80 % no aparecían con los sistemas actuales. Ya están de vuelta, y el botón M2 se puede reasignar también con las versiones nuevas de InputPlumber.
* **Ventilador del Odin 3 en Pocknix:** Panel de Control y el control de ventilador de Pocknix ya no se pelean. Al poner una curva se encarga Panel de Control y en Automático se lo devuelve a Pocknix.
* **Cambiar de escalador después de actualizar el juego:** Si una actualización del juego o HelixSR Desktop quitaban HelixSR, Escaladores seguía creyéndolo instalado y no dejaba pasar a otro escalador. Ahora se da cuenta y el cambio funciona.
* **Mako se desactiva siempre:** Si las opciones de lanzamiento de Mako cambiaban por fuera, desactivarlo o pasar a Lossless fallaba con «No se pudieron guardar los cambios». Ahora se quita sin problemas.
* **Mako en emuladores compartidos:** Con varios juegos en el mismo emulador, como Breath of the Wild y Tears of the Kingdom, Mako solo funcionaba en el primero. Ahora cada juego tiene el suyo.
* **Etiqueta de las portadas opcional:** Una opción nueva en Escaladores oculta la etiqueta verde del escalador, como «FSR 4.1», en las portadas.
* **Unifideck más limpio:** Los juegos de Unifideck que no están instalados ya no aparecen en Escaladores como juegos de Linux.
* **Avisos que ayudan a elegir:** En la Steam Machine con juegos a 4K, Escaladores avisa de que HelixSR o la calidad nativa pueden agotar la memoria de vídeo. En Where Winds Meet explica por qué OptiScaler no tiene nada que sustituir. No se bloquea nada.
* **Temas sin errores de espera en bucle:** Si una pestaña de Steam no respondía, los temas podían quedarse reintentando sin fin con errores de tiempo de espera. Ahora dejan de insistir, esperan a CSS Loader y vuelven a dejar los temas como estaban.
* **Un solo tema de teclado a la vez:** Con dos temas de teclado activos se mezclaban y el teclado quedaba a medias. Ahora, al activar uno, el anterior se apaga.
* **How Long to Beat y ProtonDB en los temas:** Los temas ya pueden mostrar cuánto se tarda en terminar un juego y su medalla de ProtonDB en la ficha del juego.
* **Fondos de vídeo tras reiniciar Steam:** Después de reiniciar Steam, algunos fondos de vídeo de Ambiente se quedaban en negro o en gris. Ahora se prepara una copia que Steam sí puede reproducir y se usa esa.
* **Trailers con temas de CSS Loader:** Con temas como Obsidian y un color puesto en el fondo de juegos recientes, ese color tapaba el trailer del juego. Ya se ve el trailer.
* **El reproductor deja libre el teclado:** El mini reproductor de Ambiente ya no se pone encima del teclado de Steam en el chat o en la búsqueda. Se esconde mientras escribes y la música sigue sonando.
* **La música ya no arranca sola:** Al encender Steam, la radio o la música de Ambiente se quedan en pausa hasta que les das al play.
* **Listas M3U pegadas como enlace:** Un enlace a una lista de canales, como la de TDTChannels, va a Listas en vez de intentar reproducirse como una sola emisora.
* **Pantalla inferior de la AYANEO Pocket DS del derecho:** Ya no sale boca abajo. Se gira según cómo está montada la pantalla en cada máquina.

### English

* **Panel de Control starts again on Armada:** After the latest Armada update it kept loading forever on the Odin 3, the Pocket Fit, the Retroid Pocket 6 and other ARM machines. It now loads normally.
* **No more freezes when waking with cores switched off:** If you had CPU cores switched off, some machines such as the Steam Deck LCD, the Legion Go or the GPD Win 5 froze when waking from sleep and needed a forced power off. Now every core comes back on right before sleeping, and your limit returns a few seconds after waking.
* **Downloads with the screen off on the Steam Deck:** Panel de Control fought Steam's download mode, and the Deck could freeze or power off while downloading with the screen off. It now leaves Steam in charge while the download lasts and takes over again when it ends.
* **The HUD really turns off:** Switching it off brought up Steam's full HUD with the frametime graph. It now disappears completely and comes back as it was when you turn it on.
* **HUD values always up to date:** TDP, power draw and fan speed froze if the HUD started after Panel de Control. It now reattaches on its own, and values that change all the time refresh every 10 seconds instead of every 2, which takes load off the HUD.
* **Battery in the HUD:** New rows show battery power draw and the time left while discharging. On Intel MSI Claw handhelds power draw no longer shows as a dash.
* **Off means off:** With fan control turned off, Panel de Control handed the fans back to automatic on every game change or wake, overriding tools like CoolerControl. It now lets go once and leaves them alone. On desktop PCs, turning board fans off now stops the curve.
* **Low TDP on the ROG Ally:** ASUS firmware does not accept less than 15 W for peaks, so at 8 W the average holds but short peaks go higher. The Power section now explains this instead of looking like it ignores your limit.
* **Power no longer stuck loading on the Legion Go S:** With firmware that is slow to answer, the Power section kept loading and startup took over a minute. It now opens normally.
* **MSI Claw:** On Intel Claw handhelds running on battery, the notice that something is changing your TDP is gone: it is the firmware's own battery limit and is now treated as one. On the Claw A8, SPPT and FPPT are back outside Anatase too.
* **Original Legion Go gets fans, charge limit and M2:** The fan curve and the 80 % charge limit were missing on current systems. They are back, and the M2 button can be remapped on newer InputPlumber versions too.
* **Odin 3 fan on Pocknix:** Panel de Control and Pocknix's fan control no longer fight. With a curve set Panel de Control takes over, and on Auto it hands the fan back to Pocknix.
* **Switching upscalers after a game update:** If a game update or HelixSR Desktop removed HelixSR, Escaladores still thought it was installed and would not switch to another upscaler. It now notices and the switch works.
* **Mako always turns off:** If Mako's launch options were changed elsewhere, turning it off or moving to Lossless failed with "Could not save the changes". It now comes off cleanly.
* **Mako on shared emulators:** With several games on the same emulator, like Breath of the Wild and Tears of the Kingdom, Mako only worked on the first one. Each game now gets its own.
* **Optional cover badges:** A new option in Escaladores hides the green upscaler badge, like "FSR 4.1", on covers.
* **Cleaner Unifideck list:** Unifideck games that are not installed no longer show up in Escaladores as Linux games.
* **Notices that help you choose:** On the Steam Machine with games at 4K, Escaladores warns that HelixSR or native quality can run out of video memory. In Where Winds Meet it explains why OptiScaler has nothing to replace. Nothing is blocked.
* **Themes without endless timeout errors:** If a Steam tab stopped answering, themes could keep retrying forever with timeout errors. They now stop insisting, wait for CSS Loader and put your themes back as they were.
* **One keyboard theme at a time:** With two keyboard themes on, they got mixed and the keyboard was left half done. Turning one on now turns the previous one off.
* **How Long to Beat and ProtonDB in themes:** Themes can now show how long a game takes to beat and its ProtonDB medal on the game page.
* **Video backgrounds after restarting Steam:** After a Steam restart, some Ambiente video backgrounds stayed black or grey. A copy that Steam can play is now made and used instead.
* **Trailers with CSS Loader themes:** With themes like Obsidian and a colour set for the recent games background, that colour covered the game trailer. The trailer now shows.
* **The player stays off the keyboard:** Ambiente's mini player no longer sits on top of Steam's keyboard in chat or search. It hides while you type and the music keeps playing.
* **Music no longer starts by itself:** When Steam starts, Ambiente's radio or music stays paused until you press play.
* **M3U lists pasted as a link:** A link to a channel list, like TDTChannels', goes to Lists instead of being played as a single station.
* **AYANEO Pocket DS bottom screen the right way up:** It no longer shows upside down. It now turns the way the screen is mounted on each machine.

### Italiano

* **Panel de Control torna ad avviarsi su Armada:** Dopo l'ultimo aggiornamento di Armada restava in caricamento infinito su Odin 3, Pocket Fit, Retroid Pocket 6 e altre macchine ARM. Ora si carica normalmente.
* **Basta blocchi al risveglio con i core spenti:** Se avevi dei core della CPU spenti, alcune macchine come Steam Deck LCD, Legion Go o GPD Win 5 si bloccavano al risveglio e bisognava forzare lo spegnimento. Ora tutti i core si riaccendono appena prima della sospensione e il tuo limite torna pochi secondi dopo il risveglio.
* **Download a schermo spento su Steam Deck:** Panel de Control litigava con la modalità download di Steam, e il Deck poteva bloccarsi o spegnersi mentre scaricava a schermo spento. Ora lascia il controllo a Steam per tutta la durata del download e lo riprende alla fine.
* **L'HUD si spegne davvero:** Disattivandolo compariva l'HUD completo di Steam con il grafico del frametime. Ora sparisce del tutto e torna com'era quando lo riattivi.
* **Valori dell'HUD sempre aggiornati:** TDP, consumo e ventola restavano bloccati se l'HUD partiva dopo Panel de Control. Ora si ricollega da solo, e i valori che cambiano di continuo si aggiornano ogni 10 secondi invece che ogni 2, alleggerendo l'HUD.
* **Batteria nell'HUD:** Nuove righe con il consumo della batteria e l'autonomia residua durante la scarica. Sulle MSI Claw con Intel il consumo non appare più come un trattino.
* **Disattivato vuol dire disattivato:** Con il controllo delle ventole spento, Panel de Control le rimetteva in automatico a ogni cambio di gioco o risveglio, scavalcando strumenti come CoolerControl. Ora le rilascia una volta e non le tocca più. Sui PC desktop, spegnere le ventole della scheda madre ora ferma la curva.
* **TDP basso su ROG Ally:** Il firmware ASUS non accetta meno di 15 W per i picchi, quindi a 8 W la media viene rispettata ma ci sono brevi picchi più alti. La sezione Potenza ora lo spiega, invece di sembrare che ignori il tuo limite.
* **Potenza non resta più in caricamento su Legion Go S:** Con il firmware lento a rispondere, la sezione Potenza restava in caricamento e l'avvio superava il minuto. Ora si apre normalmente.
* **MSI Claw:** Sulle Claw con Intel a batteria non compare più l'avviso che qualcosa cambia il tuo TDP: è il limite di batteria del firmware e ora viene trattato come tale. Sulla Claw A8 tornano SPPT e FPPT anche fuori da Anatase.
* **Legion Go originale con ventole, limite di carica e M2:** La curva delle ventole e il limite di carica all'80 % mancavano sui sistemi attuali. Sono tornati, e il tasto M2 si può rimappare anche con le versioni nuove di InputPlumber.
* **Ventola di Odin 3 su Pocknix:** Panel de Control e il controllo ventola di Pocknix non litigano più. Con una curva impostata se ne occupa Panel de Control, e in Automatico la ventola torna a Pocknix.
* **Cambiare upscaler dopo un aggiornamento del gioco:** Se un aggiornamento del gioco o HelixSR Desktop toglievano HelixSR, Escaladores lo credeva ancora installato e non lasciava passare a un altro upscaler. Ora se ne accorge e il cambio funziona.
* **Mako si disattiva sempre:** Se le opzioni di avvio di Mako venivano cambiate altrove, disattivarlo o passare a Lossless falliva con «Impossibile salvare le modifiche». Ora si toglie senza problemi.
* **Mako sugli emulatori condivisi:** Con più giochi sullo stesso emulatore, come Breath of the Wild e Tears of the Kingdom, Mako funzionava solo sul primo. Ora ogni gioco ha il suo.
* **Etichetta sulle copertine facoltativa:** Una nuova opzione in Escaladores nasconde l'etichetta verde dell'upscaler, come «FSR 4.1», sulle copertine.
* **Unifideck più pulito:** I giochi di Unifideck non installati non compaiono più in Escaladores come giochi Linux.
* **Avvisi che aiutano a scegliere:** Sulla Steam Machine con giochi in 4K, Escaladores avvisa che HelixSR o la qualità nativa possono esaurire la memoria video. In Where Winds Meet spiega perché OptiScaler non ha niente da sostituire. Non viene bloccato nulla.
* **Temi senza errori di attesa a ripetizione:** Se una scheda di Steam non rispondeva, i temi potevano riprovare all'infinito con errori di timeout. Ora smettono di insistere, aspettano CSS Loader e rimettono i temi com'erano.
* **Un solo tema della tastiera alla volta:** Con due temi della tastiera attivi si mescolavano e la tastiera restava a metà. Ora, attivandone uno, il precedente si spegne.
* **How Long to Beat e ProtonDB nei temi:** I temi ora possono mostrare quanto ci vuole a finire un gioco e la sua medaglia ProtonDB nella scheda del gioco.
* **Sfondi video dopo il riavvio di Steam:** Dopo un riavvio di Steam alcuni sfondi video di Ambiente restavano neri o grigi. Ora viene preparata una copia che Steam riesce a riprodurre e si usa quella.
* **Trailer con i temi di CSS Loader:** Con temi come Obsidian e un colore impostato per lo sfondo dei giochi recenti, quel colore copriva il trailer del gioco. Ora il trailer si vede.
* **Il lettore lascia libera la tastiera:** Il mini lettore di Ambiente non si mette più sopra la tastiera di Steam nella chat o nella ricerca. Si nasconde mentre scrivi e la musica continua.
* **La musica non parte più da sola:** All'avvio di Steam la radio o la musica di Ambiente restano in pausa finché non premi play.
* **Liste M3U incollate come link:** Un link a una lista di canali, come quella di TDTChannels, va in Liste invece di essere riprodotto come una singola emittente.
* **Schermo inferiore di AYANEO Pocket DS nel verso giusto:** Non appare più capovolto. Ora ruota secondo come è montato lo schermo su ogni macchina.

### Deutsch

* **Panel de Control startet wieder unter Armada:** Nach dem letzten Armada-Update lud es auf dem Odin 3, dem Pocket Fit, dem Retroid Pocket 6 und anderen ARM-Geräten endlos. Jetzt lädt es wieder normal.
* **Keine Hänger mehr beim Aufwachen mit abgeschalteten Kernen:** Wenn CPU-Kerne abgeschaltet waren, froren manche Geräte wie das Steam Deck LCD, der Legion Go oder der GPD Win 5 beim Aufwachen ein und mussten hart ausgeschaltet werden. Jetzt werden alle Kerne kurz vor dem Ruhezustand wieder eingeschaltet, und dein Limit kommt wenige Sekunden nach dem Aufwachen zurück.
* **Downloads bei ausgeschaltetem Bildschirm auf dem Steam Deck:** Panel de Control kam dem Download-Modus von Steam in die Quere, und das Deck konnte beim Herunterladen mit ausgeschaltetem Bildschirm hängen bleiben oder sich ausschalten. Jetzt überlässt es Steam die Kontrolle, solange der Download läuft, und übernimmt danach wieder.
* **Das HUD geht wirklich aus:** Beim Ausschalten erschien das vollständige HUD von Steam mit der Frametime-Grafik. Jetzt verschwindet es ganz und kommt beim Einschalten so zurück, wie es war.
* **HUD-Werte immer aktuell:** TDP, Verbrauch und Lüfter froren ein, wenn das HUD nach Panel de Control startete. Jetzt verbindet es sich von selbst neu, und Werte, die sich ständig ändern, werden alle 10 statt alle 2 Sekunden aktualisiert, was das HUD entlastet.
* **Akku im HUD:** Neue Zeilen zeigen beim Entladen den Akkuverbrauch und die Restlaufzeit. Auf MSI Claw mit Intel erscheint der Verbrauch nicht mehr als Strich.
* **Aus heißt aus:** Bei ausgeschalteter Lüftersteuerung setzte Panel de Control die Lüfter bei jedem Spielwechsel oder Aufwachen auf Automatik zurück und überging Tools wie CoolerControl. Jetzt gibt es sie einmal frei und lässt sie danach in Ruhe. Auf Desktop-PCs stoppt das Ausschalten der Mainboard-Lüfter jetzt die Kurve.
* **Niedriger TDP auf dem ROG Ally:** Die ASUS-Firmware akzeptiert für Spitzen nicht weniger als 15 W, daher hält bei 8 W der Durchschnitt, aber kurze Spitzen liegen höher. Der Bereich Leistung erklärt das jetzt, statt so zu wirken, als würde er dein Limit ignorieren.
* **Leistung lädt auf dem Legion Go S nicht mehr endlos:** Mit Firmware, die langsam antwortet, blieb der Bereich Leistung beim Laden hängen und der Start dauerte über eine Minute. Jetzt öffnet er normal.
* **MSI Claw:** Auf Claw mit Intel im Akkubetrieb erscheint der Hinweis, dass etwas deinen TDP ändert, nicht mehr: Das ist das Akkulimit der Firmware und wird jetzt auch so behandelt. Auf dem Claw A8 sind SPPT und FPPT auch außerhalb von Anatase zurück.
* **Original Legion Go mit Lüftern, Ladelimit und M2:** Lüfterkurve und 80-%-Ladelimit fehlten auf aktuellen Systemen. Sie sind zurück, und die M2-Taste lässt sich auch mit neueren InputPlumber-Versionen belegen.
* **Odin-3-Lüfter unter Pocknix:** Panel de Control und die Lüftersteuerung von Pocknix kommen sich nicht mehr in die Quere. Mit einer Kurve übernimmt Panel de Control, auf Automatisch geht der Lüfter zurück an Pocknix.
* **Upscaler nach einem Spiel-Update wechseln:** Wenn ein Spiel-Update oder HelixSR Desktop HelixSR entfernt hatte, hielt Escaladores es weiter für installiert und ließ keinen anderen Upscaler zu. Jetzt merkt es das und der Wechsel klappt.
* **Mako lässt sich immer ausschalten:** Wurden die Startoptionen von Mako anderswo geändert, schlug Ausschalten oder der Wechsel zu Lossless mit „Änderungen konnten nicht gespeichert werden“ fehl. Jetzt wird es sauber entfernt.
* **Mako auf gemeinsam genutzten Emulatoren:** Mit mehreren Spielen auf demselben Emulator, etwa Breath of the Wild und Tears of the Kingdom, funktionierte Mako nur beim ersten. Jetzt hat jedes Spiel sein eigenes.
* **Abzeichen auf den Covern optional:** Eine neue Option in Escaladores blendet das grüne Upscaler-Abzeichen wie „FSR 4.1“ auf den Covern aus.
* **Aufgeräumtere Unifideck-Liste:** Nicht installierte Unifideck-Spiele erscheinen in Escaladores nicht mehr als Linux-Spiele.
* **Hinweise, die bei der Wahl helfen:** Auf der Steam Machine mit Spielen in 4K warnt Escaladores, dass HelixSR oder native Qualität den Grafikspeicher erschöpfen können. Bei Where Winds Meet erklärt es, warum OptiScaler nichts zu ersetzen hat. Nichts wird blockiert.
* **Themes ohne endlose Timeout-Fehler:** Wenn ein Steam-Tab nicht mehr antwortete, konnten Themes endlos mit Timeout-Fehlern neu versuchen. Jetzt hören sie auf, warten auf CSS Loader und stellen deine Themes wieder so her, wie sie waren.
* **Nur ein Tastatur-Theme gleichzeitig:** Mit zwei aktiven Tastatur-Themes vermischten sie sich und die Tastatur blieb halb fertig. Jetzt schaltet das Aktivieren eines Themes das vorherige ab.
* **How Long to Beat und ProtonDB in Themes:** Themes können jetzt auf der Spielseite anzeigen, wie lange ein Spiel dauert und welche ProtonDB-Medaille es hat.
* **Videohintergründe nach einem Steam-Neustart:** Nach einem Neustart von Steam blieben manche Videohintergründe in Ambiente schwarz oder grau. Jetzt wird eine Kopie erstellt, die Steam abspielen kann, und diese verwendet.
* **Trailer mit CSS-Loader-Themes:** Mit Themes wie Obsidian und einer Farbe für den Hintergrund der zuletzt gespielten Spiele verdeckte diese Farbe den Trailer. Jetzt ist der Trailer zu sehen.
* **Der Player lässt die Tastatur frei:** Der Mini-Player von Ambiente liegt nicht mehr über der Steam-Tastatur im Chat oder in der Suche. Er blendet sich beim Tippen aus und die Musik läuft weiter.
* **Musik startet nicht mehr von selbst:** Beim Start von Steam bleiben Radio oder Musik in Ambiente pausiert, bis du auf Play drückst.
* **Als Link eingefügte M3U-Listen:** Ein Link zu einer Senderliste, etwa der von TDTChannels, landet unter Listen, statt als einzelner Sender abgespielt zu werden.
* **Unterer Bildschirm des AYANEO Pocket DS richtig herum:** Er steht nicht mehr auf dem Kopf. Er dreht sich jetzt so, wie der Bildschirm im jeweiligen Gerät eingebaut ist.

### Português (Brasil)

* **Panel de Control volta a abrir no Armada:** Depois da última atualização do Armada ele ficava carregando sem parar no Odin 3, no Pocket Fit, no Retroid Pocket 6 e em outras máquinas ARM. Agora carrega normalmente.
* **Chega de travar ao acordar com núcleos desligados:** Se você tinha núcleos da CPU desligados, algumas máquinas como o Steam Deck LCD, o Legion Go ou o GPD Win 5 travavam ao voltar do repouso e era preciso forçar o desligamento. Agora todos os núcleos ligam logo antes de suspender, e seu limite volta alguns segundos depois de acordar.
* **Downloads com a tela apagada no Steam Deck:** O Panel de Control brigava com o modo de download da Steam, e o Deck podia travar ou desligar baixando com a tela apagada. Agora ele deixa a Steam no controle enquanto o download dura e retoma quando termina.
* **O HUD desliga de verdade:** Ao desativar, aparecia o HUD completo da Steam com o gráfico de frametime. Agora ele some por completo e volta como estava quando você liga de novo.
* **Valores do HUD sempre atualizados:** TDP, consumo e ventoinha ficavam congelados se o HUD abrisse depois do Panel de Control. Agora ele se reconecta sozinho, e o que muda o tempo todo atualiza a cada 10 segundos em vez de a cada 2, aliviando o HUD.
* **Bateria no HUD:** Novas linhas mostram o consumo da bateria e o tempo restante enquanto ela descarrega. Nos MSI Claw com Intel o consumo não aparece mais como um traço.
* **Desligado é desligado:** Com o controle das ventoinhas desligado, o Panel de Control as devolvia ao automático a cada troca de jogo ou ao acordar, passando por cima de ferramentas como o CoolerControl. Agora ele solta uma vez e não mexe mais. Nos PCs de mesa, desligar as ventoinhas da placa agora para a curva.
* **TDP baixo no ROG Ally:** O firmware da ASUS não aceita menos de 15 W nos picos, então com 8 W a média é respeitada, mas há picos curtos mais altos. A seção Potência agora explica isso, em vez de parecer que ignora seu limite.
* **Potência não fica mais carregando no Legion Go S:** Com o firmware que demora a responder, a seção Potência ficava carregando e a inicialização passava de um minuto. Agora abre normalmente.
* **MSI Claw:** Nos Claw com Intel na bateria, o aviso de que algo está mudando seu TDP não aparece mais: é o limite de bateria do próprio firmware e agora é tratado assim. No Claw A8, SPPT e FPPT voltam também fora do Anatase.
* **Legion Go original com ventoinhas, limite de carga e M2:** A curva das ventoinhas e o limite de carga em 80 % não apareciam nos sistemas atuais. Voltaram, e o botão M2 pode ser remapeado também nas versões novas do InputPlumber.
* **Ventoinha do Odin 3 no Pocknix:** O Panel de Control e o controle de ventoinha do Pocknix não brigam mais. Com uma curva definida, o Panel de Control assume, e no Automático devolve a ventoinha ao Pocknix.
* **Trocar de upscaler depois de atualizar o jogo:** Se uma atualização do jogo ou o HelixSR Desktop tiravam o HelixSR, o Escaladores continuava achando que ele estava instalado e não deixava trocar de upscaler. Agora ele percebe e a troca funciona.
* **Mako sempre desliga:** Se as opções de inicialização do Mako fossem mudadas por fora, desligar ou trocar para o Lossless falhava com "Não foi possível salvar as alterações". Agora ele sai sem problemas.
* **Mako em emuladores compartilhados:** Com vários jogos no mesmo emulador, como Breath of the Wild e Tears of the Kingdom, o Mako só funcionava no primeiro. Agora cada jogo tem o seu.
* **Etiqueta nas capas opcional:** Uma opção nova no Escaladores esconde a etiqueta verde do upscaler, como "FSR 4.1", nas capas.
* **Lista do Unifideck mais limpa:** Jogos do Unifideck que não estão instalados não aparecem mais no Escaladores como jogos de Linux.
* **Avisos que ajudam a escolher:** No Steam Machine com jogos em 4K, o Escaladores avisa que o HelixSR ou a qualidade nativa podem esgotar a memória de vídeo. Em Where Winds Meet, explica por que o OptiScaler não tem nada para substituir. Nada é bloqueado.
* **Temas sem erros de espera sem fim:** Se uma aba da Steam parava de responder, os temas podiam ficar tentando de novo sem parar com erros de tempo esgotado. Agora eles param de insistir, esperam o CSS Loader e deixam seus temas como estavam.
* **Um tema de teclado por vez:** Com dois temas de teclado ativos eles se misturavam e o teclado ficava pela metade. Agora, ao ativar um, o anterior é desligado.
* **How Long to Beat e ProtonDB nos temas:** Os temas agora podem mostrar quanto tempo leva para terminar um jogo e a medalha do ProtonDB na página do jogo.
* **Fundos de vídeo depois de reiniciar a Steam:** Depois de reiniciar a Steam, alguns fundos de vídeo do Ambiente ficavam pretos ou cinza. Agora é feita uma cópia que a Steam consegue reproduzir, e ela é usada no lugar.
* **Trailers com temas do CSS Loader:** Com temas como o Obsidian e uma cor definida no fundo dos jogos recentes, essa cor cobria o trailer do jogo. Agora o trailer aparece.
* **O player deixa o teclado livre:** O mini player do Ambiente não fica mais em cima do teclado da Steam no chat ou na busca. Ele se esconde enquanto você digita e a música continua tocando.
* **A música não começa mais sozinha:** Ao abrir a Steam, o rádio ou a música do Ambiente ficam pausados até você apertar play.
* **Listas M3U coladas como link:** Um link para uma lista de canais, como a da TDTChannels, vai para Listas em vez de tocar como uma única rádio.
* **Tela inferior do AYANEO Pocket DS do lado certo:** Ela não aparece mais de cabeça para baixo. Agora gira conforme a tela está montada em cada máquina.

### Français

* **Panel de Control redémarre sur Armada :** Après la dernière mise à jour d'Armada, il chargeait sans fin sur l'Odin 3, la Pocket Fit, la Retroid Pocket 6 et d'autres machines ARM. Il se charge de nouveau normalement.
* **Fini les blocages au réveil avec des cœurs désactivés :** Si vous aviez désactivé des cœurs du processeur, certaines machines comme le Steam Deck LCD, la Legion Go ou le GPD Win 5 se figeaient au sortir de la veille et il fallait forcer l'extinction. Désormais tous les cœurs se rallument juste avant la mise en veille, et votre limite revient quelques secondes après le réveil.
* **Téléchargements écran éteint sur le Steam Deck :** Panel de Control se battait avec le mode téléchargement de Steam, et le Deck pouvait se figer ou s'éteindre en téléchargeant écran éteint. Il laisse maintenant Steam aux commandes pendant le téléchargement et reprend la main à la fin.
* **Le HUD s'éteint vraiment :** En le désactivant, le HUD complet de Steam apparaissait avec le graphique du frametime. Il disparaît maintenant complètement et revient tel quel quand vous le rallumez.
* **Valeurs du HUD toujours à jour :** Le TDP, la consommation et le ventilateur restaient figés si le HUD démarrait après Panel de Control. Il se reconnecte maintenant tout seul, et les valeurs qui changent sans arrêt se mettent à jour toutes les 10 secondes au lieu de 2, ce qui allège le HUD.
* **La batterie dans le HUD :** De nouvelles lignes affichent la consommation de la batterie et l'autonomie restante pendant la décharge. Sur les MSI Claw Intel, la consommation ne s'affiche plus comme un tiret.
* **Désactivé veut dire désactivé :** Avec le contrôle des ventilateurs coupé, Panel de Control les remettait en automatique à chaque changement de jeu ou réveil, en écrasant des outils comme CoolerControl. Il les libère maintenant une fois et n'y touche plus. Sur les PC de bureau, couper les ventilateurs de la carte mère arrête désormais la courbe.
* **TDP bas sur la ROG Ally :** Le firmware ASUS n'accepte pas moins de 15 W pour les pics, donc à 8 W la moyenne est respectée mais de courts pics montent plus haut. La section Puissance l'explique maintenant, au lieu de donner l'impression d'ignorer votre limite.
* **Puissance ne reste plus en chargement sur la Legion Go S :** Avec un firmware lent à répondre, la section Puissance restait en chargement et le démarrage dépassait la minute. Elle s'ouvre maintenant normalement.
* **MSI Claw :** Sur les Claw Intel sur batterie, l'avertissement indiquant que quelque chose modifie votre TDP a disparu : c'est la limite batterie du firmware, désormais traitée comme telle. Sur la Claw A8, SPPT et FPPT reviennent aussi en dehors d'Anatase.
* **Legion Go d'origine avec ventilateurs, limite de charge et M2 :** La courbe des ventilateurs et la limite de charge à 80 % manquaient sur les systèmes actuels. Elles sont de retour, et le bouton M2 peut aussi être réassigné avec les nouvelles versions d'InputPlumber.
* **Ventilateur de l'Odin 3 sous Pocknix :** Panel de Control et le contrôle du ventilateur de Pocknix ne se battent plus. Avec une courbe, Panel de Control prend la main, et en Automatique il rend le ventilateur à Pocknix.
* **Changer d'upscaler après une mise à jour du jeu :** Si une mise à jour du jeu ou HelixSR Desktop retirait HelixSR, Escaladores le croyait toujours installé et refusait de passer à un autre upscaler. Il s'en rend compte maintenant et le changement fonctionne.
* **Mako se désactive toujours :** Si les options de lancement de Mako étaient modifiées ailleurs, le désactiver ou passer à Lossless échouait avec « Impossible d'enregistrer les modifications ». Il se retire maintenant proprement.
* **Mako sur les émulateurs partagés :** Avec plusieurs jeux sur le même émulateur, comme Breath of the Wild et Tears of the Kingdom, Mako ne fonctionnait que sur le premier. Chaque jeu a maintenant le sien.
* **Badge sur les jaquettes facultatif :** Une nouvelle option dans Escaladores masque le badge vert de l'upscaler, comme « FSR 4.1 », sur les jaquettes.
* **Liste Unifideck plus propre :** Les jeux Unifideck non installés n'apparaissent plus dans Escaladores comme des jeux Linux.
* **Des avertissements qui aident à choisir :** Sur la Steam Machine avec des jeux en 4K, Escaladores prévient que HelixSR ou la qualité native peuvent épuiser la mémoire vidéo. Dans Where Winds Meet, il explique pourquoi OptiScaler n'a rien à remplacer. Rien n'est bloqué.
* **Thèmes sans erreurs d'attente à répétition :** Si un onglet de Steam ne répondait plus, les thèmes pouvaient réessayer sans fin avec des erreurs de délai dépassé. Ils arrêtent maintenant d'insister, attendent CSS Loader et remettent vos thèmes comme avant.
* **Un seul thème de clavier à la fois :** Avec deux thèmes de clavier actifs, ils se mélangeaient et le clavier restait à moitié appliqué. Activer un thème désactive maintenant le précédent.
* **How Long to Beat et ProtonDB dans les thèmes :** Les thèmes peuvent maintenant afficher le temps nécessaire pour finir un jeu et sa médaille ProtonDB sur la page du jeu.
* **Fonds vidéo après un redémarrage de Steam :** Après un redémarrage de Steam, certains fonds vidéo d'Ambiente restaient noirs ou gris. Une copie que Steam sait lire est maintenant préparée et utilisée à la place.
* **Bandes-annonces avec les thèmes CSS Loader :** Avec des thèmes comme Obsidian et une couleur choisie pour le fond des jeux récents, cette couleur masquait la bande-annonce. Elle s'affiche maintenant.
* **Le lecteur laisse le clavier libre :** Le mini-lecteur d'Ambiente ne se place plus au-dessus du clavier de Steam dans le chat ou la recherche. Il se cache pendant la saisie et la musique continue.
* **La musique ne démarre plus toute seule :** Au lancement de Steam, la radio ou la musique d'Ambiente restent en pause jusqu'à ce que vous appuyiez sur lecture.
* **Listes M3U collées comme lien :** Un lien vers une liste de chaînes, comme celle de TDTChannels, va dans Listes au lieu d'être lu comme une seule station.
* **Écran inférieur de l'AYANEO Pocket DS dans le bon sens :** Il ne s'affiche plus à l'envers. Il pivote maintenant selon le montage de l'écran sur chaque machine.

## [0.88.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.87.0...panel-de-control-v0.88.0) (2026-11-11)


### Español

* **Preparado para Vida 0.2.0:** La nueva versión de Vida necesita este Panel de Control, así que actualiza primero aquí y Vida te llegará justo después.
* **Botones de los temas en sus ajustes:** Los temas ya pueden poner sus propios botones al lado del de actualizar. Vida estrena uno para restablecer el menú principal si te has liado colocando burbujas, y te pregunta antes de hacerlo.
* **Tus fotos de fondo:** Desde el modo organizar de Vida puedes elegir cualquier foto tuya con el explorador de Ambiente y ponerla de fondo en una página. Se ajusta sola a tu pantalla y, si la quitas, deja de ocupar espacio.
* **Personalización va al momento:** Lo que cambias en la app de Vida se aplica en el acto, sin avisos de guardado ni errores en Temas y sin tocar los estilos de otros temas. También ve las portadas de todos tus juegos de Steam.
* **Tu música manda:** Si tienes música puesta en Ambiente, Vida baja la suya y vuelve cuando termina la tuya.

### English

* **Ready for Vida 0.2.0:** The new Vida needs this version of Panel de Control, so update here first and Vida will follow right after.
* **Theme buttons in their settings:** Themes can now add their own buttons next to the update one. Vida uses it to reset the home screen when your bubbles end up all over the place, and asks before doing it.
* **Your photos as backgrounds:** In Vida's organise mode you can pick any of your photos with Ambiente's explorer and set it as a page background. It fits your screen on its own and stops taking up space once you remove it.
* **Customisation applies right away:** Whatever you change in Vida's app takes effect straight away, with no saving notice or errors in Themes, and other themes' styles stay as they were. It also sees the artwork of every game on your Steam account.
* **Your music comes first:** If you have music playing in Ambiente, Vida turns its own down and comes back when yours ends.

### Italiano

* **Pronto per Vida 0.2.0:** La nuova Vida ha bisogno di questo Panel de Control, quindi aggiorna prima qui e Vida arriverà subito dopo.
* **Pulsanti dei temi nelle loro impostazioni:** I temi ora possono mettere i propri pulsanti accanto a quello di aggiornamento. Vida ne usa uno per ripristinare il menu principale quando le bolle sono finite un po' ovunque, e chiede prima di farlo.
* **Le tue foto come sfondo:** Dalla modalità organizza di Vida puoi scegliere una tua foto con l'esploratore di Ambiente e metterla come sfondo di una pagina. Si adatta da sola allo schermo e, se la togli, non occupa più spazio.
* **Personalizzazione si applica subito:** Quello che cambi nell'app di Vida vale all'istante, senza avvisi di salvataggio né errori in Temi, e gli stili degli altri temi restano come sono. Vede anche le copertine di tutti i tuoi giochi di Steam.
* **La tua musica ha la precedenza:** Se hai musica in riproduzione in Ambiente, Vida abbassa la sua e riprende quando la tua finisce.

### Deutsch

* **Bereit für Vida 0.2.0:** Das neue Vida braucht diese Version von Panel de Control. Aktualisiere also zuerst hier, Vida folgt gleich danach.
* **Theme-Schaltflächen in den Einstellungen:** Themes können jetzt eigene Schaltflächen neben die zum Aktualisieren setzen. Vida nutzt das, um den Startbildschirm zurückzusetzen, wenn deine Blasen kreuz und quer liegen, und fragt vorher nach.
* **Deine Fotos als Hintergrund:** Im Ordnen-Modus von Vida kannst du mit dem Explorer von Ambiente ein eigenes Foto als Hintergrund einer Seite wählen. Es passt sich von selbst an deinen Bildschirm an und belegt keinen Platz mehr, sobald du es entfernst.
* **Personalisierung wirkt sofort:** Was du in Vidas App änderst, gilt sofort, ohne Speicherhinweis oder Fehler unter Themes, und die Stile anderer Themes bleiben, wie sie sind. Sie sieht außerdem die Bilder aller Spiele in deinem Steam-Konto.
* **Deine Musik hat Vorrang:** Läuft in Ambiente deine Musik, wird Vida leiser und kommt zurück, wenn deine endet.

### Português (Brasil)

* **Pronto para o Vida 0.2.0:** O novo Vida precisa desta versão do Panel de Control, então atualize aqui primeiro e o Vida chega logo em seguida.
* **Botões dos temas nos ajustes:** Os temas agora podem colocar botões próprios ao lado do de atualizar. O Vida usa isso para redefinir o menu principal quando suas bolhas ficam espalhadas, e pergunta antes de fazer.
* **Suas fotos como fundo:** No modo organizar do Vida, você escolhe qualquer foto sua pelo explorador do Ambiente e coloca como fundo de uma página. Ela se ajusta sozinha à tela e para de ocupar espaço quando você tira.
* **Personalização vale na hora:** O que você muda no app do Vida vale na hora, sem aviso de salvamento nem erros em Temas, e os estilos de outros temas continuam como estavam. Ele também vê as capas de todos os jogos da sua conta Steam.
* **Sua música vem primeiro:** Se tem música tocando no Ambiente, o Vida abaixa a dele e volta quando a sua termina.

### Français

* **Prêt pour Vida 0.2.0 :** Le nouveau Vida a besoin de cette version de Panel de Control. Mettez d'abord à jour ici, Vida suivra juste après.
* **Les boutons des thèmes dans leurs réglages :** Les thèmes peuvent maintenant placer leurs propres boutons à côté de celui de mise à jour. Vida s'en sert pour réinitialiser l'écran d'accueil quand vos bulles sont un peu partout, et demande avant de le faire.
* **Vos photos en fond :** Depuis le mode organisation de Vida, choisissez n'importe quelle photo avec l'explorateur d'Ambiente et mettez-la en fond d'une page. Elle s'adapte seule à votre écran et ne prend plus de place une fois retirée.
* **La personnalisation s'applique tout de suite :** Ce que vous changez dans l'app de Vida s'applique aussitôt, sans avis d'enregistrement ni erreurs dans Thèmes, et les styles des autres thèmes restent tels quels. Elle voit aussi les illustrations de tous les jeux de votre compte Steam.
* **Votre musique passe avant :** Si de la musique joue dans Ambiente, Vida baisse la sienne et revient quand la vôtre se termine.

## [0.87.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.86.1...panel-de-control-v0.87.0) (2026-11-11)


### Español

* **FSR 4 en Resident Evil 2, 3, 4 y 7:** Escaladores los prepara por completo. Solo hay que descargar un archivo que Panel de Control no puede repartir; la ficha del juego abre su página y lo recoge sola cuando llega a Descargas.
* **Baldur's Gate 3 sin pasos a mano:** Con Proton, el juego arranca directo donde funciona FSR 4 y la ficha indica que hay que elegir DLSS en el juego. La versión de Linux ya no pide un ejecutable que no existe: se reconoce como juego de Linux, con Mako y Lossless Scaling.
* **Juegos añadidos con PortProton, Unifideck o un script:** Salían como juegos de Linux y solo ofrecían Mako. Ahora se reconocen como juegos de Windows y los ajustes se guardan donde cada lanzador los lee.
* **Final Fantasy VII Remake ya no se queda atascado:** La instalación fallaba y después siempre salía «No se pudo completar la restauración». Además, los componentes de Windows que necesita se instalan aunque Proton esté en otra biblioteca o en la tarjeta SD; si aun así faltan, el juego se instala igual y la ficha ofrece reintentarlo.
* **Lossless Scaling se instala en Bazzite:** La instalación se quedaba a medias y fallaba una y otra vez.
* **Mako de otra herramienta:** Un resto del plugin MAKO antiguo ya no bloquea Mako en todos los juegos. Si un juego conserva esa configuración, la ficha ofrece limpiarla, y Mako se puede volver a activar aunque sus opciones de lanzamiento se hubieran borrado a mano.
* **El estado dice la verdad en juegos DirectX 11:** Se quedaban en «instalado» y el aviso en el juego solo mostraba la generación de frames, aunque FSR 4 estuviera funcionando.
* **Nada se bloquea por un mod que falta:** Los juegos que necesitan un mod aparte se pueden activar igual, con un aviso de una línea.

### English

* **FSR 4 in Resident Evil 2, 3, 4 and 7:** Upscalers sets them up completely. Only one file has to be downloaded by hand, because Panel de Control cannot redistribute it; the game page opens its page and picks the file up once it lands in Downloads.
* **Baldur's Gate 3 with no manual steps:** With Proton, the game starts straight where FSR 4 works and the page says to pick DLSS in the game. The Linux version no longer asks for an executable that does not exist: it is recognised as a Linux game, with Mako and Lossless Scaling.
* **Games added through PortProton, Unifideck or a script:** They showed up as Linux games and only offered Mako. They are now recognised as Windows games, and the settings are saved where each launcher reads them.
* **Final Fantasy VII Remake no longer gets stuck:** The install failed and afterwards "Restoration could not be completed" came up every time. The Windows components it needs also install when Proton lives in another library or on the SD card; if they are still missing, the game installs anyway and the page offers to retry.
* **Lossless Scaling installs on Bazzite:** The install stopped halfway and failed over and over.
* **Mako from another tool:** A leftover from the old MAKO plugin no longer blocks Mako in every game. If a game still carries that setup, the page offers to clear it, and Mako can be turned on again even after its launch options were deleted by hand.
* **The status tells the truth in DirectX 11 games:** They stayed at "installed" and the in-game notice only showed frame generation, even with FSR 4 running.
* **A missing mod never blocks anything:** Games that need a separate mod can still be activated, with a one-line notice.

### Italiano

* **FSR 4 in Resident Evil 2, 3, 4 e 7:** Upscaler li prepara per intero. Va scaricato a mano un solo file, che Panel de Control non può distribuire; la scheda del gioco apre la sua pagina e lo raccoglie da sola quando arriva in Download.
* **Baldur's Gate 3 senza passaggi manuali:** Con Proton il gioco parte direttamente dove funziona FSR 4 e la scheda indica di scegliere DLSS nel gioco. La versione Linux non chiede più un eseguibile che non esiste: viene riconosciuta come gioco Linux, con Mako e Lossless Scaling.
* **Giochi aggiunti con PortProton, Unifideck o uno script:** Comparivano come giochi Linux e offrivano solo Mako. Ora vengono riconosciuti come giochi Windows e le impostazioni si salvano dove ogni launcher le legge.
* **Final Fantasy VII Remake non si blocca più:** L'installazione falliva e poi compariva sempre «Ripristino incompleto». Inoltre i componenti di Windows necessari si installano anche se Proton si trova in un'altra libreria o sulla scheda SD; se mancano comunque, il gioco si installa lo stesso e la scheda propone di riprovare.
* **Lossless Scaling si installa su Bazzite:** L'installazione si fermava a metà e falliva ogni volta.
* **Mako di un altro strumento:** Un residuo del vecchio plugin MAKO non blocca più Mako in tutti i giochi. Se un gioco conserva quella configurazione, la scheda propone di rimuoverla, e Mako si può riattivare anche dopo che le sue opzioni di avvio sono state cancellate a mano.
* **Lo stato dice il vero nei giochi DirectX 11:** Restavano su «installato» e l'avviso nel gioco mostrava solo la generazione di frame, anche con FSR 4 in funzione.
* **Una mod mancante non blocca nulla:** I giochi che richiedono una mod a parte si possono attivare comunque, con un avviso di una riga.

### Deutsch

* **FSR 4 in Resident Evil 2, 3, 4 und 7:** Upscaler richtet sie vollständig ein. Nur eine Datei muss von Hand heruntergeladen werden, weil Panel de Control sie nicht weitergeben darf; die Spielseite öffnet ihre Seite und übernimmt die Datei, sobald sie in Downloads liegt.
* **Baldur's Gate 3 ohne Handarbeit:** Mit Proton startet das Spiel direkt dort, wo FSR 4 funktioniert, und die Seite weist darauf hin, im Spiel DLSS zu wählen. Die Linux-Version fragt nicht mehr nach einer Programmdatei, die es nicht gibt: Sie wird als Linux-Spiel erkannt, mit Mako und Lossless Scaling.
* **Über PortProton, Unifideck oder ein Skript hinzugefügte Spiele:** Sie erschienen als Linux-Spiele und boten nur Mako an. Jetzt werden sie als Windows-Spiele erkannt, und die Einstellungen landen dort, wo der jeweilige Launcher sie liest.
* **Final Fantasy VII Remake bleibt nicht mehr hängen:** Die Installation schlug fehl und danach erschien jedes Mal „Wiederherstellung nicht abgeschlossen“. Außerdem werden die benötigten Windows-Komponenten auch dann installiert, wenn Proton in einer anderen Bibliothek oder auf der SD-Karte liegt; fehlen sie trotzdem, wird das Spiel dennoch eingerichtet und die Seite bietet einen neuen Versuch an.
* **Lossless Scaling lässt sich auf Bazzite installieren:** Die Installation blieb auf halbem Weg stehen und schlug immer wieder fehl.
* **Mako aus einem anderen Tool:** Ein Überbleibsel des alten MAKO-Plugins sperrt Mako nicht mehr in allen Spielen. Trägt ein Spiel diese Einrichtung noch, bietet die Seite an, sie zu entfernen, und Mako lässt sich wieder einschalten, auch wenn seine Startoptionen von Hand gelöscht wurden.
* **Der Status stimmt bei DirectX-11-Spielen:** Sie blieben bei „installiert“ und der Hinweis im Spiel zeigte nur die Frame-Generierung, obwohl FSR 4 lief.
* **Ein fehlender Mod sperrt nichts:** Spiele, die einen separaten Mod brauchen, lassen sich trotzdem aktivieren, mit einem einzeiligen Hinweis.

### Português (Brasil)

* **FSR 4 em Resident Evil 2, 3, 4 e 7:** O Upscalers prepara tudo. Só um arquivo precisa ser baixado à mão, porque o Panel de Control não pode distribuí-lo; a página do jogo abre o site dele e recolhe o arquivo sozinha quando ele chega em Downloads.
* **Baldur's Gate 3 sem passos manuais:** Com o Proton, o jogo abre direto onde o FSR 4 funciona e a página avisa para escolher DLSS no jogo. A versão de Linux não pede mais um executável que não existe: é reconhecida como jogo de Linux, com Mako e Lossless Scaling.
* **Jogos adicionados pelo PortProton, Unifideck ou um script:** Apareciam como jogos de Linux e só ofereciam o Mako. Agora são reconhecidos como jogos de Windows, e os ajustes são salvos onde cada launcher os lê.
* **Final Fantasy VII Remake não trava mais:** A instalação falhava e depois sempre aparecia «Não foi possível concluir a restauração». Além disso, os componentes do Windows necessários são instalados mesmo com o Proton em outra biblioteca ou no cartão SD; se ainda faltarem, o jogo é instalado assim mesmo e a página oferece tentar de novo.
* **Lossless Scaling instala no Bazzite:** A instalação parava no meio e falhava repetidamente.
* **Mako de outra ferramenta:** Um resto do plugin MAKO antigo não bloqueia mais o Mako em todos os jogos. Se um jogo ainda traz essa configuração, a página oferece limpá-la, e o Mako pode ser ativado de novo mesmo depois de suas opções de inicialização terem sido apagadas à mão.
* **O status diz a verdade em jogos DirectX 11:** Ficavam em «instalado» e o aviso no jogo só mostrava a geração de frames, mesmo com o FSR 4 funcionando.
* **Um mod que falta não bloqueia nada:** Jogos que precisam de um mod à parte podem ser ativados do mesmo jeito, com um aviso de uma linha.

### Français

* **FSR 4 dans Resident Evil 2, 3, 4 et 7 :** Upscalers les prépare entièrement. Un seul fichier est à télécharger à la main, car Panel de Control ne peut pas le redistribuer ; la page du jeu ouvre sa page et récupère le fichier dès qu'il arrive dans Téléchargements.
* **Baldur's Gate 3 sans étape manuelle :** Avec Proton, le jeu démarre directement là où FSR 4 fonctionne et la page indique de choisir DLSS dans le jeu. La version Linux ne demande plus un exécutable qui n'existe pas : elle est reconnue comme un jeu Linux, avec Mako et Lossless Scaling.
* **Jeux ajoutés via PortProton, Unifideck ou un script :** Ils apparaissaient comme des jeux Linux et ne proposaient que Mako. Ils sont désormais reconnus comme des jeux Windows, et les réglages sont enregistrés là où chaque lanceur les lit.
* **Final Fantasy VII Remake ne reste plus bloqué :** L'installation échouait, puis « La restauration a échoué » s'affichait à chaque fois. De plus, les composants Windows nécessaires s'installent même si Proton se trouve dans une autre bibliothèque ou sur la carte SD ; s'ils manquent malgré tout, le jeu est installé quand même et la page propose de réessayer.
* **Lossless Scaling s'installe sur Bazzite :** L'installation s'arrêtait en cours de route et échouait sans cesse.
* **Mako d'un autre outil :** Un reste de l'ancien plugin MAKO ne bloque plus Mako dans tous les jeux. Si un jeu garde cette configuration, la page propose de l'effacer, et Mako peut être réactivé même après la suppression manuelle de ses options de lancement.
* **L'état dit vrai dans les jeux DirectX 11 :** Ils restaient sur « installé » et l'avis en jeu n'affichait que la génération d'images, alors que FSR 4 fonctionnait.
* **Un mod manquant ne bloque rien :** Les jeux qui demandent un mod à part peuvent être activés quand même, avec un avis d'une ligne.

## [0.86.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.86.0...panel-de-control-v0.86.1) (2026-11-10)


### Español

* **La biblioteca de Steam vuelve a funcionar:** Desde 0.86.0, al abrir la biblioteca, el engranaje de un juego o sus propiedades podía salir una pantalla de error que culpaba a Panel de Control, y solo se iba reiniciando Steam. Pasaba cuando Steam tardaba en cargar tus colecciones. Ya no ocurre, y si te había pasado, se arregla solo al actualizar, sin reiniciar Steam.
* **Reportes más completos:** Los reportes incluyen ahora los errores de la propia interfaz de Steam, para dar antes con fallos como este.

### English

* **Steam's library works again:** Since 0.86.0, opening the library, a game's gear menu or its properties could end on an error screen blaming Panel de Control, and only restarting Steam made it go away. It happened when Steam was slow to load your collections. That no longer happens, and if it already hit you, updating fixes it on its own, without restarting Steam.
* **More complete reports:** Reports now include errors from Steam's own interface, so problems like this one are found much sooner.

### Italiano

* **La libreria di Steam torna a funzionare:** Dalla 0.86.0, aprendo la libreria, l'ingranaggio di un gioco o le sue proprietà poteva comparire una schermata di errore che dava la colpa a Panel de Control, e spariva solo riavviando Steam. Succedeva quando Steam era lento a caricare le tue raccolte. Ora non succede più e, se ti era già capitato, aggiornando si risolve da solo, senza riavviare Steam.
* **Segnalazioni più complete:** Le segnalazioni ora includono gli errori dell'interfaccia di Steam stessa, così problemi come questo si trovano molto prima.

### Deutsch

* **Die Steam-Bibliothek funktioniert wieder:** Seit 0.86.0 konnte beim Öffnen der Bibliothek, des Zahnrads eines Spiels oder seiner Eigenschaften ein Fehlerbildschirm erscheinen, der Panel de Control die Schuld gab, und nur ein Neustart von Steam half. Das passierte, wenn Steam deine Sammlungen nur langsam lud. Das kommt nicht mehr vor, und falls es dich schon erwischt hat, behebt das Update es von selbst, ohne Steam neu zu starten.
* **Vollständigere Berichte:** Berichte enthalten jetzt auch Fehler aus der Oberfläche von Steam selbst, damit Probleme wie dieses viel früher auffallen.

### Português (Brasil)

* **A biblioteca da Steam voltou a funcionar:** Desde a 0.86.0, ao abrir a biblioteca, a engrenagem de um jogo ou as propriedades dele, podia aparecer uma tela de erro culpando o Panel de Control, que só sumia reiniciando a Steam. Acontecia quando a Steam demorava para carregar suas coleções. Isso não acontece mais e, se já tinha acontecido com você, a atualização resolve sozinha, sem reiniciar a Steam.
* **Relatórios mais completos:** Os relatórios agora incluem os erros da própria interface da Steam, para encontrar problemas como este bem antes.

### Français

* **La bibliothèque Steam fonctionne à nouveau :** Depuis la 0.86.0, ouvrir la bibliothèque, la roue crantée d'un jeu ou ses propriétés pouvait afficher un écran d'erreur qui accusait Panel de Control, et seul un redémarrage de Steam le faisait disparaître. Cela arrivait quand Steam tardait à charger tes collections. Ça n'arrive plus et, si c'était déjà le cas, la mise à jour le corrige toute seule, sans redémarrer Steam.
* **Rapports plus complets :** Les rapports incluent désormais les erreurs de l'interface de Steam elle-même, pour repérer bien plus tôt des problèmes comme celui-ci.

## [0.86.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.85.0...panel-de-control-v0.86.0) (2026-11-09)


### Español

* **FSR 4 en todas las consolas AMD:** La ROG Ally con Ryzen Z1 y la Legion Go 2 no se reconocían como AMD y Escaladores no dejaba usar FSR 4. Ahora se reconocen todas, y si el nombre del chip no basta, Panel de Control identifica la gráfica directamente.
* **Escaladores nunca te bloquea una versión:** Puedes elegir cualquiera. En gráficas AMD no verás avisos; en otras, las versiones que quizá no funcionen llevan una nota corta.
* **Reportes más útiles:** Cuando nos envías un reporte, incluye tu gráfica y las versiones de Escaladores que te ofrecía Panel de Control, para encontrar el fallo sin tener que preguntarte.

### English

* **FSR 4 on every AMD handheld:** The ROG Ally with the Ryzen Z1 and the Legion Go 2 weren't recognised as AMD, so Upscalers wouldn't let you use FSR 4. They're all recognised now, and when the chip's name isn't enough, Panel de Control identifies the graphics chip directly.
* **Upscalers never blocks a version:** You can pick any of them. On AMD graphics you won't see any warnings; elsewhere, versions that may not work carry a short note.
* **More useful reports:** When you send us a report, it includes your graphics chip and the Upscalers versions Panel de Control offered you, so we can find the problem without having to ask.

### Italiano

* **FSR 4 su tutte le console AMD:** Il ROG Ally con Ryzen Z1 e il Legion Go 2 non venivano riconosciuti come AMD e Upscaler non permetteva di usare FSR 4. Ora vengono riconosciuti tutti e, quando il nome del chip non basta, Panel de Control identifica direttamente la scheda grafica.
* **Upscaler non blocca mai una versione:** Puoi sceglierne qualsiasi. Sulle schede grafiche AMD non vedrai avvisi; sulle altre, le versioni che potrebbero non funzionare hanno una breve nota.
* **Segnalazioni più utili:** Quando ci invii una segnalazione, include la tua scheda grafica e le versioni di Upscaler che Panel de Control ti offriva, così troviamo il problema senza doverti chiedere nulla.

### Deutsch

* **FSR 4 auf allen AMD-Handhelds:** Der ROG Ally mit Ryzen Z1 und der Legion Go 2 wurden nicht als AMD erkannt, daher ließ Upscaler FSR 4 nicht zu. Jetzt werden alle erkannt, und reicht der Chipname nicht aus, erkennt Panel de Control den Grafikchip direkt.
* **Upscaler sperrt nie eine Version:** Du kannst jede wählen. Mit AMD-Grafik siehst du keine Warnungen; bei anderen tragen Versionen, die eventuell nicht laufen, einen kurzen Hinweis.
* **Hilfreichere Berichte:** Wenn du uns einen Bericht schickst, enthält er deinen Grafikchip und die Upscaler-Versionen, die Panel de Control dir angeboten hat, damit wir das Problem finden, ohne nachfragen zu müssen.

### Português (Brasil)

* **FSR 4 em todos os portáteis AMD:** O ROG Ally com Ryzen Z1 e o Legion Go 2 não eram reconhecidos como AMD, e o Upscalers não deixava usar o FSR 4. Agora todos são reconhecidos e, quando o nome do chip não basta, o Panel de Control identifica a placa de vídeo diretamente.
* **O Upscalers nunca bloqueia uma versão:** Você pode escolher qualquer uma. Em placas AMD você não verá avisos; nas outras, as versões que talvez não funcionem trazem uma nota curta.
* **Relatórios mais úteis:** Quando você nos envia um relatório, ele inclui sua placa de vídeo e as versões do Upscalers que o Panel de Control oferecia, para encontrarmos o problema sem precisar perguntar.

### Français

* **FSR 4 sur toutes les consoles AMD :** La ROG Ally avec Ryzen Z1 et la Legion Go 2 n’étaient pas reconnues comme AMD, et Upscalers ne permettait pas d’utiliser FSR 4. Elles sont désormais toutes reconnues, et quand le nom de la puce ne suffit pas, Panel de Control identifie directement la puce graphique.
* **Upscalers ne bloque jamais une version :** Vous pouvez choisir n’importe laquelle. Avec une puce graphique AMD, vous ne verrez aucun avertissement ; sur les autres, les versions qui risquent de ne pas fonctionner portent une courte note.
* **Des rapports plus utiles :** Quand vous nous envoyez un rapport, il inclut votre puce graphique et les versions d’Upscalers que Panel de Control vous proposait, pour trouver le problème sans avoir à vous le demander.

## [0.85.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.84.4...panel-de-control-v0.85.0) (2026-11-09)


### Español

* **Escaladores:** Elige para cada juego FSR 4 con OptiScaler, el cambio de DLL de FSR, HelixSR o el FSR 4 de Proton, y Panel de Control hace el resto: descarga la última versión verificada, instala lo que el juego necesite (como REFramework o Luma) y lo deja todo como estaba al quitarlo. Cada juego trae una sugerencia, pero puedes elegir la combinación que quieras.
* **Generación de fotogramas:** Añade Mako o Lossless Scaling, o usa la del propio juego o la de OptiScaler.
* **Cambios con el juego abierto:** La calidad y la nitidez se guardan para el próximo arranque, y una nueva versión se instala al cerrar el juego o al momento con «Reiniciar el juego».
* **Grupos de juegos para todos los temas:** Crea grupos a mano o por reglas (instalados, tiempo jugado, compatibilidad con Deck, etiquetas y más) y todos los temas compatibles verán los mismos. También puedes importar tus pestañas de Tab Master.
* **Ambiente en temas con inicio propio:** La banda sonora, el tráiler y el fondo del juego seleccionado ya funcionan en los temas que dibujan su propio inicio.
* **Logo de las portadas a tu medida:** Ajusta el tamaño y la posición del logo desde el editor de portadas.

### English

* **Upscalers:** Pick FSR 4 through OptiScaler, an FSR DLL swap, HelixSR or Proton's FSR 4 for each game, and Panel de Control does the rest: it downloads the newest verified version, installs whatever the game needs (like REFramework or Luma) and puts everything back when you remove it. Each game comes with a suggestion, but you can choose any combination you like.
* **Frame generation:** Add Mako or Lossless Scaling, or use the game's own or OptiScaler's.
* **Changes while you play:** Quality and sharpness are saved for the next launch, and a new version installs when you close the game, or right away with "Restart the game".
* **Game groups for every theme:** Create groups by hand or with rules (installed, time played, Deck compatibility, tags and more), and every compatible theme sees the same ones. You can also import your Tab Master tabs.
* **Ambiente in themes with their own Home:** The selected game's soundtrack, trailer and background now work in themes that draw their own Home.
* **Cover logos your way:** Adjust the logo's size and position in the cover editor.

### Italiano

* **Upscaler:** Scegli per ogni gioco FSR 4 con OptiScaler, la sostituzione della DLL di FSR, HelixSR o l’FSR 4 di Proton, e Panel de Control fa il resto: scarica l’ultima versione verificata, installa ciò che serve al gioco (come REFramework o Luma) e rimette tutto com’era quando lo rimuovi. Ogni gioco ha un suggerimento, ma puoi scegliere la combinazione che preferisci.
* **Generazione dei fotogrammi:** Aggiungi Mako o Lossless Scaling, oppure usa quella del gioco o di OptiScaler.
* **Modifiche a gioco aperto:** Qualità e nitidezza vengono salvate per il prossimo avvio, e una nuova versione si installa quando chiudi il gioco, o subito con «Riavvia il gioco».
* **Gruppi di giochi per tutti i temi:** Crea gruppi a mano o con regole (installati, tempo di gioco, compatibilità con Deck, tag e altro) e tutti i temi compatibili vedranno gli stessi. Puoi anche importare le tue schede di Tab Master.
* **Ambiente nei temi con una home propria:** La colonna sonora, il trailer e lo sfondo del gioco selezionato ora funzionano anche nei temi che disegnano la propria home.
* **Logo delle copertine come vuoi tu:** Regola dimensione e posizione del logo dall’editor delle copertine.

### Deutsch

* **Upscaler:** Wähle für jedes Spiel FSR 4 über OptiScaler, den Austausch der FSR-DLL, HelixSR oder Protons FSR 4, und Panel de Control erledigt den Rest: Es lädt die neueste geprüfte Version, installiert, was das Spiel braucht (etwa REFramework oder Luma), und stellt beim Entfernen alles wieder her. Jedes Spiel bringt einen Vorschlag mit, du kannst aber jede Kombination wählen.
* **Bildgenerierung:** Füge Mako oder Lossless Scaling hinzu oder nutze die des Spiels oder von OptiScaler.
* **Änderungen bei laufendem Spiel:** Qualität und Schärfe werden für den nächsten Start gespeichert, und eine neue Version wird beim Schließen des Spiels installiert oder sofort mit „Spiel neu starten“.
* **Spielgruppen für alle Themes:** Erstelle Gruppen von Hand oder mit Regeln (installiert, Spielzeit, Deck-Kompatibilität, Tags und mehr), und alle unterstützten Themes sehen dieselben. Du kannst auch deine Tab-Master-Tabs importieren.
* **Ambiente in Themes mit eigenem Startbildschirm:** Soundtrack, Trailer und Hintergrund des ausgewählten Spiels funktionieren jetzt auch in Themes, die ihren eigenen Startbildschirm zeichnen.
* **Cover-Logos nach deinem Geschmack:** Passe Größe und Position des Logos im Cover-Editor an.

### Português (Brasil)

* **Upscalers:** Escolha para cada jogo o FSR 4 com OptiScaler, a troca da DLL do FSR, o HelixSR ou o FSR 4 do Proton, e o Panel de Control faz o resto: baixa a versão verificada mais recente, instala o que o jogo precisar (como REFramework ou Luma) e deixa tudo como estava quando você remove. Cada jogo vem com uma sugestão, mas você pode escolher a combinação que quiser.
* **Geração de quadros:** Adicione Mako ou Lossless Scaling, ou use a do próprio jogo ou a do OptiScaler.
* **Mudanças com o jogo aberto:** Qualidade e nitidez ficam salvas para a próxima abertura, e uma nova versão é instalada quando você fecha o jogo, ou na hora com "Reiniciar o jogo".
* **Grupos de jogos para todos os temas:** Crie grupos à mão ou com regras (instalados, tempo jogado, compatibilidade com o Deck, tags e mais), e todos os temas compatíveis veem os mesmos. Você também pode importar suas abas do Tab Master.
* **Ambiente em temas com início próprio:** A trilha sonora, o trailer e o fundo do jogo selecionado agora funcionam nos temas que desenham o próprio início.
* **Logo das capas do seu jeito:** Ajuste o tamanho e a posição do logo no editor de capas.

### Français

* **Upscalers :** Choisissez pour chaque jeu FSR 4 avec OptiScaler, le remplacement de la DLL FSR, HelixSR ou le FSR 4 de Proton, et Panel de Control s’occupe du reste : il télécharge la dernière version vérifiée, installe ce dont le jeu a besoin (comme REFramework ou Luma) et remet tout en place quand vous le retirez. Chaque jeu propose une suggestion, mais vous pouvez choisir la combinaison que vous voulez.
* **Génération d’images :** Ajoutez Mako ou Lossless Scaling, ou utilisez celle du jeu ou celle d’OptiScaler.
* **Des changements en cours de partie :** La qualité et la netteté sont enregistrées pour le prochain lancement, et une nouvelle version s’installe à la fermeture du jeu, ou tout de suite avec « Relancer le jeu ».
* **Des groupes de jeux pour tous les thèmes :** Créez des groupes à la main ou avec des règles (installés, temps de jeu, compatibilité Deck, tags et plus), et tous les thèmes compatibles voient les mêmes. Vous pouvez aussi importer vos onglets Tab Master.
* **Ambiente dans les thèmes avec leur propre accueil :** La bande-son, la bande-annonce et le fond du jeu sélectionné fonctionnent désormais dans les thèmes qui dessinent leur propre accueil.
* **Le logo des jaquettes à votre goût :** Réglez la taille et la position du logo dans l’éditeur de jaquettes.

## [0.84.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.84.3...panel-de-control-v0.84.4) (2026-11-08)


### Español

* **El botón Xbox vuelve a sacarte del juego en Windows:** En la ROG Xbox Ally, Windows se queda ahora el botón Xbox para la Game Bar y Steam no lo recibía, así que con Vida o Duo no había forma de salir de un juego. Ahora te lleva al inicio del tema, también desde apps como Fotos o Trofeos. La Game Bar se sigue abriendo.
* **Pausa del juego en los menús, ahora también en Windows:** Si la activas en tu tema (en Vida viene apagada), el juego se detiene mientras estás en sus menús y sigue al volver, como ya pasaba en SteamOS.

### English

* **The Xbox button takes you out of your game again on Windows:** On the ROG Xbox Ally, Windows now keeps the Xbox button for Game Bar and Steam never got it, so with Vida or Duo there was no way to leave a game. It now takes you to your theme's home, also from apps like Photos or Trophies. Game Bar still opens.
* **Pause the game in menus, now on Windows too:** If you turn it on in your theme (it's off by default in Vida), your game stops while you're in its menus and picks up when you go back, as it already did on SteamOS.

### Italiano

* **Il tasto Xbox torna a farti uscire dal gioco su Windows:** Sulla ROG Xbox Ally, Windows ora tiene il tasto Xbox per la Game Bar e Steam non lo riceveva, quindi con Vida o Duo non c'era modo di uscire da un gioco. Ora ti porta alla home del tema, anche da app come Foto o Trofei. La Game Bar continua ad aprirsi.
* **Pausa del gioco nei menu, ora anche su Windows:** Se la attivi nel tuo tema (in Vida è disattivata), il gioco si ferma mentre sei nei suoi menu e riprende quando torni, come già succedeva su SteamOS.

### Deutsch

* **Die Xbox-Taste bringt dich unter Windows wieder aus dem Spiel:** Auf dem ROG Xbox Ally behält Windows die Xbox-Taste jetzt für die Game Bar, und Steam bekam sie nicht mit. Mit Vida oder Duo kam man so nicht mehr aus einem Spiel heraus. Jetzt bringt sie dich zum Startbildschirm des Themes, auch aus Apps wie Fotos oder Trophäen. Die Game Bar öffnet sich weiterhin.
* **Spielpause in den Menüs, jetzt auch unter Windows:** Wenn du sie in deinem Theme einschaltest (in Vida ist sie aus), hält das Spiel an, solange du in den Menüs bist, und läuft weiter, wenn du zurückkehrst, wie schon unter SteamOS.

### Português (Brasil)

* **O botão Xbox volta a tirar você do jogo no Windows:** No ROG Xbox Ally, o Windows agora reserva o botão Xbox para a Game Bar e o Steam não o recebia, então com Vida ou Duo não havia como sair de um jogo. Agora ele leva você ao início do tema, também a partir de apps como Fotos ou Troféus. A Game Bar continua abrindo.
* **Pausa do jogo nos menus, agora também no Windows:** Se você ativá-la no seu tema (no Vida ela vem desligada), o jogo para enquanto você está nos menus e continua quando você volta, como já acontecia no SteamOS.

### Français

* **Le bouton Xbox vous fait de nouveau quitter le jeu sous Windows :** Sur la ROG Xbox Ally, Windows garde désormais le bouton Xbox pour la Game Bar et Steam ne le recevait pas : avec Vida ou Duo, impossible de quitter un jeu. Il vous ramène maintenant à l’accueil du thème, y compris depuis des apps comme Photos ou Trophées. La Game Bar s’ouvre toujours.
* **Pause du jeu dans les menus, désormais aussi sous Windows :** Si vous l’activez dans votre thème (elle est désactivée par défaut dans Vida), le jeu s’arrête pendant que vous êtes dans ses menus et reprend à votre retour, comme c’était déjà le cas sous SteamOS.

## [0.84.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.84.2...panel-de-control-v0.84.3) (2026-11-06)


### Español

* **Menos parpadeos al usar temas:** Corregida la comprobación de fondos que podía hacer aparecer el indicador de volumen sin tocarlo o provocar destellos en los menús. Se respeta el fondo que hayas elegido.
* **El sonido del juego y tu música, a tu gusto:** Ahora puedes dar más protagonismo a uno u otra con un solo control de balance. Los controles de volumen por separado siguen en Más ajustes.
* **Capturas directas a Imágenes en Windows:** Los temas compatibles pueden guardarlas sin abrir el explorador ni sacarte de Steam, también si tienes la carpeta Imágenes en otra ubicación.

### English

* **Less flicker when using themes:** Fixed a background check that could make the volume indicator appear on its own or cause menus to flash. Your chosen background is respected.
* **Balance your game and your music:** A single balance control now lets you give either one more room. Separate volume controls are still available in More settings.
* **Save screenshots straight to Pictures on Windows:** Compatible themes can save them without opening File Explorer or taking you out of Steam, even if your Pictures folder is stored elsewhere.

### Italiano

* **Meno sfarfallii con i temi:** Corretto un controllo degli sfondi che poteva far apparire da solo l’indicatore del volume o causare lampeggi nei menu. Lo sfondo che hai scelto viene rispettato.
* **Il gioco e la tua musica, come piacciono a te:** Un solo controllo di bilanciamento permette di dare più spazio all’uno o all’altra. I volumi separati restano disponibili in Altre impostazioni.
* **Screenshot direttamente in Immagini su Windows:** I temi compatibili possono salvarli senza aprire Esplora file né farti uscire da Steam, anche se la cartella Immagini si trova altrove.

### Deutsch

* **Weniger Flackern mit Themes:** Eine Hintergrundprüfung konnte die Lautstärkeanzeige von selbst einblenden oder Menüs kurz aufblitzen lassen. Das ist korrigiert, und dein gewählter Hintergrund bleibt berücksichtigt.
* **Spiel und Musik nach deinem Geschmack:** Mit einem einzigen Balance-Regler kannst du jetzt entweder das Spiel oder deine Musik stärker hervorheben. Die getrennten Lautstärkeregler findest du weiterhin unter Weitere Einstellungen.
* **Screenshots unter Windows direkt in Bilder speichern:** Unterstützte Themes können sie speichern, ohne den Explorer zu öffnen oder Steam zu verlassen, auch wenn dein Bilder-Ordner an einem anderen Ort liegt.

### Português (Brasil)

* **Menos piscadas ao usar temas:** Corrigida uma verificação dos fundos que podia fazer o indicador de volume aparecer sozinho ou os menus piscarem. O fundo que você escolheu continua sendo respeitado.
* **O som do jogo e sua música do seu jeito:** Agora dá para destacar um ou outro com um único controle de balanço. Os controles de volume separados continuam em Mais configurações.
* **Capturas direto para Imagens no Windows:** Os temas compatíveis podem salvá-las sem abrir o Explorador de Arquivos nem tirar você do Steam, mesmo que a pasta Imagens esteja em outro local.

### Français

* **Moins de clignotements avec les thèmes :** Une vérification des fonds pouvait faire apparaître toute seule la barre de volume ou faire clignoter les menus. C’est corrigé, et le fond que vous avez choisi est respecté.
* **Le jeu et votre musique, comme vous les aimez :** Un seul curseur de balance permet désormais de donner plus de place à l’un ou à l’autre. Les volumes séparés restent disponibles dans Plus de réglages.
* **Les captures directement dans Images sous Windows :** Les thèmes compatibles peuvent les enregistrer sans ouvrir l’Explorateur de fichiers ni vous faire quitter Steam, même si votre dossier Images se trouve ailleurs.

## [0.84.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.84.1...panel-de-control-v0.84.2) (2026-11-05)


### Español

* **Instalar Panel de Control ya no baja la potencia:** En las Legion y en la Steam Deck, la primera vez parte de los vatios que ya tenía la consola, así que los juegos van igual hasta que muevas el control. Antes empezaba con un valor más bajo; en una Legion Go S eran 15 W cuando SteamOS da hasta 33 W, y se notaba en los FPS.
* **En la Legion Go y la Legion Go S, desactivar el TDP devuelve la potencia de SteamOS:** Si desactivas el control de TDP de Panel de Control o lo desinstalas, la consola vuelve a la potencia que le da SteamOS. Antes se quedaba con los últimos vatios de Panel de Control hasta reiniciar.

### English

* **Installing Panel de Control no longer lowers your power:** On Legion devices and the Steam Deck, it now starts from the watts your device was already using, so games run the same until you move the slider. Before, it started lower; on a Legion Go S that meant 15 W while SteamOS allows up to 33 W, and the drop showed in your FPS.
* **On the Legion Go and Legion Go S, turning TDP off gives power back to SteamOS:** If you turn off Panel de Control's TDP control or uninstall it, your device goes back to the power SteamOS gives it. Before, it kept Panel de Control's last watts until you restarted.

### Italiano

* **Installare Panel de Control non abbassa più la potenza:** Sui Legion e sullo Steam Deck, la prima volta parte dai watt che la console stava già usando, quindi i giochi vanno come prima finché non sposti il cursore. Prima partiva da un valore più basso; su una Legion Go S erano 15 W mentre SteamOS arriva a 33 W, e si notava negli FPS.
* **Su Legion Go e Legion Go S, disattivare il TDP restituisce la potenza di SteamOS:** Se disattivi il controllo del TDP di Panel de Control o lo disinstalli, la console torna alla potenza che le dà SteamOS. Prima restava con gli ultimi watt di Panel de Control fino al riavvio.

### Deutsch

* **Die Installation von Panel de Control senkt die Leistung nicht mehr:** Auf Legion-Geräten und dem Steam Deck startet es beim ersten Mal mit den Watt, die das Gerät schon nutzte. Spiele laufen also gleich, bis du den Regler bewegst. Vorher startete es niedriger; auf einer Legion Go S waren es 15 W, obwohl SteamOS bis zu 33 W erlaubt, und das sah man an den FPS.
* **Auf Legion Go und Legion Go S gibt das Ausschalten des TDP die Leistung an SteamOS zurück:** Wenn du die TDP-Steuerung von Panel de Control ausschaltest oder es deinstallierst, kehrt das Gerät zu der Leistung zurück, die SteamOS ihm gibt. Vorher blieben bis zum Neustart die letzten Watt von Panel de Control aktiv.

### Português (Brasil)

* **Instalar o Panel de Control não reduz mais a potência:** Nos Legion e no Steam Deck, na primeira vez ele parte dos watts que o aparelho já usava, então os jogos rodam igual até você mexer no controle. Antes começava com um valor mais baixo; num Legion Go S eram 15 W enquanto o SteamOS libera até 33 W, e isso aparecia nos FPS.
* **No Legion Go e no Legion Go S, desativar o TDP devolve a potência do SteamOS:** Se você desativar o controle de TDP do Panel de Control ou desinstalá-lo, o aparelho volta à potência que o SteamOS dá a ele. Antes ficava com os últimos watts do Panel de Control até reiniciar.

### Français

* **Installer Panel de Control ne baisse plus la puissance :** Sur les Legion et le Steam Deck, il part la première fois des watts que la console utilisait déjà, donc les jeux tournent pareil tant que tu ne touches pas au curseur. Avant, il démarrait plus bas ; sur une Legion Go S c’était 15 W alors que SteamOS va jusqu’à 33 W, et ça se voyait sur les FPS.
* **Sur la Legion Go et la Legion Go S, désactiver le TDP rend la puissance à SteamOS :** Si tu désactives le contrôle du TDP de Panel de Control ou que tu le désinstalles, la console revient à la puissance que lui donne SteamOS. Avant, elle gardait les derniers watts de Panel de Control jusqu’au redémarrage.

## [0.84.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.84.0...panel-de-control-v0.84.1) (2026-11-05)

### Español

* **Vuelve a usar la máquina sin acordarte del Modo Descarga:** Si empiezas a navegar y sigues usándola, se desactiva solo y recupera tus ajustes de rendimiento. Un toque para despertar la pantalla lo mantiene activo.
* **Reportes más útiles:** Recogen mejor qué estaba consumiendo recursos y cómo estaban los ajustes de rendimiento, para ayudarnos a encontrar la causa de los problemas de lentitud.

### English

* **Pick up your device without worrying about Download Mode:** When you start navigating and keep using it, Download Mode turns off automatically and restores your performance settings. A single tap to wake the screen leaves it on.
* **More useful reports:** Reports give us a clearer picture of what was using resources and which performance settings were active, helping us track down slowdowns.

### Italiano

* **Riprendi a usare il dispositivo senza pensare alla modalità Download:** Quando inizi a navigare e continui a usarlo, la modalità si disattiva da sola e ripristina le tue impostazioni di prestazioni. Un tocco per riattivare lo schermo la lascia attiva.
* **Segnalazioni più utili:** Mostrano meglio cosa stava consumando risorse e quali impostazioni di prestazioni erano attive, aiutandoci a trovare la causa dei rallentamenti.

### Deutsch

* **Nutze dein Gerät wieder, ohne an den Download-Modus denken zu müssen:** Wenn du durch die Menüs navigierst und das Gerät weiter bedienst, schaltet sich der Modus automatisch aus und stellt deine Leistungseinstellungen wieder her. Ein kurzes Antippen zum Aufwecken des Bildschirms lässt ihn aktiv.
* **Aussagekräftigere Fehlerberichte:** Sie zeigen genauer, was Ressourcen verbraucht hat und welche Leistungseinstellungen aktiv waren. So können wir die Ursache von Verlangsamungen besser finden.

### Português (Brasil)

* **Volte a usar o dispositivo sem se preocupar com o Modo Download:** Ao começar a navegar e continuar usando o aparelho, o modo é desativado sozinho e suas configurações de desempenho são restauradas. Um toque para acender a tela mantém o modo ativo.
* **Relatos mais úteis:** Mostram melhor o que estava consumindo recursos e quais configurações de desempenho estavam ativas, ajudando a encontrar a causa da lentidão.

### Français

* **Reprenez votre appareil sans penser au mode Téléchargement :** Lorsque vous commencez à naviguer et continuez à l’utiliser, le mode se désactive tout seul et rétablit vos réglages de performances. Un simple appui pour réveiller l’écran le laisse actif.
* **Des rapports plus utiles :** Ils montrent plus clairement ce qui consommait des ressources et les réglages de performances actifs, pour nous aider à trouver la cause des ralentissements.

## [0.84.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.83.0...panel-de-control-v0.84.0) (2026-11-04)


### Español

* **Menús fluidos con un juego abierto:** Los temas pueden pausar el juego mientras su menú está encima, así el menú va fluido aunque el juego sea muy exigente. El juego vuelve en cuanto regresas a él, y solo se pausa si el tema lo ofrece y tú activas su opción.

### English

* **Smooth menus with a game open:** Themes can pause the game while their menu is on top, so the menu stays smooth even with a demanding game. The game resumes as soon as you go back to it, and it only pauses if the theme offers it and you turn its option on.

### Italiano

* **Menu fluidi con un gioco aperto:** I temi possono mettere in pausa il gioco mentre il loro menu è sopra, così il menu resta fluido anche con un gioco esigente. Il gioco riprende appena ci torni e va in pausa solo se il tema lo offre e attivi la sua opzione.

### Deutsch

* **Flüssige Menüs bei offenem Spiel:** Themes können das Spiel anhalten, solange ihr Menü darüber liegt, damit das Menü auch bei einem anspruchsvollen Spiel flüssig bleibt. Das Spiel läuft weiter, sobald du zurückkehrst, und es wird nur angehalten, wenn das Theme das anbietet und du seine Option einschaltest.

### Português (Brasil)

* **Menus fluidos com um jogo aberto:** Os temas podem pausar o jogo enquanto o menu deles está por cima, assim o menu fica fluido mesmo com um jogo pesado. O jogo volta assim que você retorna a ele, e só é pausado se o tema oferecer isso e você ativar a opção.

### Français

* **Des menus fluides avec un jeu ouvert :** Les thèmes peuvent mettre le jeu en pause tant que leur menu est par-dessus, pour que le menu reste fluide même avec un jeu exigeant. Le jeu reprend dès que tu y reviens, et il ne se met en pause que si le thème le propose et que tu actives son option.

## [0.83.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.82.1...panel-de-control-v0.83.0) (2026-11-04)


### Español

* **La MSI Claw 8 EX AI+ ya aplica el TDP:** Panel de Control la reconoce como lo que es, con su rango de 8 a 35 W y los botones M1 y M2. El límite que eliges ahora sí cambia lo que consume el procesador; antes el control se movía pero el consumo seguía igual.
* **TDP más fiable en Intel:** En portátiles Intel como la MSI Claw o la OneXPlayer 3, a veces el procesador se quedaba por debajo del TDP que ponías. Ahora se aplica el valor que eliges, y si dejas de controlar el TDP desde Panel de Control, la consola recupera el que tenía.
* **Sin parones al volver del reposo:** Panel de Control ya no se queda congelado unos segundos al despertar la consola tras un reposo largo.

### English

* **The MSI Claw 8 EX AI+ now applies TDP:** Panel de Control recognizes it properly, with its 8 to 35 W range and the M1 and M2 buttons. The limit you choose now actually changes what the processor draws; before, the control moved but power stayed the same.
* **More reliable TDP on Intel:** On Intel handhelds like the MSI Claw or the OneXPlayer 3, the processor sometimes stayed below the TDP you set. Now the value you choose is applied, and if you stop managing TDP from Panel de Control, the console gets back the one it had.
* **No more freezes after sleep:** Panel de Control no longer freezes for a few seconds when the console wakes up from a long sleep.

### Italiano

* **La MSI Claw 8 EX AI+ ora applica il TDP:** Panel de Control la riconosce correttamente, con l'intervallo da 8 a 35 W e i pulsanti M1 e M2. Il limite che scegli ora cambia davvero il consumo del processore; prima il controllo si spostava ma il consumo restava uguale.
* **TDP più affidabile su Intel:** Sulle console portatili Intel come la MSI Claw o la OneXPlayer 3, a volte il processore restava sotto il TDP impostato. Ora viene applicato il valore che scegli e, se smetti di gestire il TDP da Panel de Control, la console torna a quello che aveva.
* **Niente blocchi dopo lo standby:** Panel de Control non si blocca più per qualche secondo quando la console si risveglia da uno standby lungo.

### Deutsch

* **Die MSI Claw 8 EX AI+ übernimmt jetzt die TDP:** Panel de Control erkennt sie richtig, mit ihrem Bereich von 8 bis 35 W und den Tasten M1 und M2. Das gewählte Limit verändert jetzt wirklich, wie viel der Prozessor verbraucht; vorher bewegte sich der Regler, aber der Verbrauch blieb gleich.
* **Zuverlässigere TDP bei Intel:** Auf Intel-Handhelds wie der MSI Claw oder der OneXPlayer 3 blieb der Prozessor manchmal unter der eingestellten TDP. Jetzt wird der gewählte Wert übernommen, und wenn du die TDP nicht mehr über Panel de Control steuerst, bekommt die Konsole ihren vorherigen Wert zurück.
* **Keine Hänger nach dem Ruhezustand:** Panel de Control friert nicht mehr für einige Sekunden ein, wenn die Konsole aus einem langen Ruhezustand aufwacht.

### Português (Brasil)

* **O MSI Claw 8 EX AI+ agora aplica o TDP:** O Panel de Control reconhece o aparelho corretamente, com a faixa de 8 a 35 W e os botões M1 e M2. O limite que você escolhe agora muda de verdade o consumo do processador; antes o controle se mexia, mas o consumo continuava igual.
* **TDP mais confiável em Intel:** Em portáteis Intel como o MSI Claw ou o OneXPlayer 3, às vezes o processador ficava abaixo do TDP que você definia. Agora o valor escolhido é aplicado e, se você deixar de controlar o TDP pelo Panel de Control, o console volta ao que tinha.
* **Sem travadas ao sair da suspensão:** O Panel de Control não fica mais travado por alguns segundos quando o console acorda depois de uma suspensão longa.

### Français

* **La MSI Claw 8 EX AI+ applique maintenant le TDP :** Panel de Control la reconnaît correctement, avec sa plage de 8 à 35 W et les boutons M1 et M2. La limite que tu choisis change maintenant vraiment la consommation du processeur ; avant, le réglage bougeait mais la consommation restait la même.
* **TDP plus fiable sur Intel :** Sur les consoles portables Intel comme la MSI Claw ou la OneXPlayer 3, le processeur restait parfois en dessous du TDP choisi. Maintenant la valeur que tu choisis est appliquée et, si tu arrêtes de gérer le TDP depuis Panel de Control, la console retrouve celle qu'elle avait.
* **Plus de blocages au réveil :** Panel de Control ne se fige plus quelques secondes quand la console se réveille après une longue mise en veille.

## [0.82.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.82.0...panel-de-control-v0.82.1) (2026-11-03)


### Español

* **Tus canciones al elegir Mi música:** Si antes estabas escuchando la radio, ahora se reproducen las canciones de tu biblioteca en lugar de volver a la emisora anterior.
* **Fondos que cargan con más cuidado:** Ambiente conserva el fondo anterior o el de Steam mientras carga un vídeo o tráiler, y vuelve a intentarlo si falla. Además, algunos cambios de apariencia ya no se confunden con un tema que sustituye el fondo.
* **Tú decides qué limpiar:** Los juegos ya no desaparecen de Limpieza cuando Panel no puede comprobar si sus datos están en uso. Puedes revisar el motivo y marcarlos igualmente tras aceptar un aviso. Solo te lo pedirá una vez por sesión; después, la explicación queda junto a la entrada.
* **Una gráfica para ver los tirones:** El HUD permite añadir una gráfica de frametime, que muestra cuánto tarda cada fotograma y ayuda a ver los picos. También se oculta correctamente «Display server» al desmarcarlo y se eliminan los separadores vacíos del HUD horizontal.
* **Los botones del inventario quedan a mano:** Las fichas del inventario de Steam se mantienen dentro de la pantalla al crecer. Si no cabe todo, puedes desplazarte por su contenido y llegar a los controles con el mando.
* **Reportar un problema de Ambiente:** Al enviar un reporte, ya puedes elegir Ambiente para los problemas de fondos, música o radio.

### English

* **Your songs when you choose My music:** If you were listening to the radio, your library's songs now play instead of returning to the previous station.
* **Smoother background loading:** Ambient keeps the previous background or Steam's background visible while a video or trailer loads, and retries if it fails. Some appearance changes are also no longer mistaken for a theme that replaces the background.
* **You choose what to clean:** Games no longer disappear from Cleanup when Panel cannot check whether their data is in use. You can review the reason and select them anyway after accepting a warning. You only need to accept it once per session; afterwards, the explanation stays beside the entry.
* **A graph to help spot stutters:** The HUD now offers a frametime graph showing how long each frame takes, making spikes easier to spot. Unchecking “Display server” also hides it correctly, and empty separators are removed from the horizontal HUD.
* **Inventory buttons stay within reach:** Steam inventory item panels stay on screen as they grow. If the content does not fit, you can scroll through it and reach the controls with your controller.
* **Report an Ambient problem:** When sending a report, you can now choose Ambient for background, music or radio problems.

### Italiano

* **Le tue canzoni quando scegli La mia musica:** Se prima ascoltavi la radio, ora partono le canzoni della tua libreria invece di tornare alla stazione precedente.
* **Sfondi che si caricano meglio:** Atmosfera mantiene lo sfondo precedente o quello di Steam mentre carica un video o un trailer e riprova se il caricamento fallisce. Alcune modifiche all'aspetto non vengono più scambiate per un tema che sostituisce lo sfondo.
* **Decidi tu cosa pulire:** I giochi non scompaiono più da Pulizia quando Panel non riesce a verificare se i loro dati sono in uso. Puoi leggere il motivo e selezionarli comunque dopo aver accettato un avviso. Ti verrà chiesto solo una volta per sessione; poi la spiegazione resta accanto alla voce.
* **Un grafico per individuare gli scatti:** Nell'HUD puoi aggiungere un grafico del frametime, che mostra quanto tempo richiede ogni fotogramma e aiuta a vedere i picchi. Disattivando «Display server» la voce viene nascosta correttamente e nell'HUD orizzontale non restano separatori vuoti.
* **I pulsanti dell'inventario restano raggiungibili:** Le schede degli oggetti nell'inventario di Steam rimangono dentro lo schermo quando si espandono. Se il contenuto non entra tutto, puoi scorrerlo e raggiungere i comandi con il controller.
* **Segnalare un problema di Atmosfera:** Quando invii una segnalazione, puoi scegliere Atmosfera per i problemi di sfondi, musica o radio.

### Deutsch

* **Deine Songs unter Meine Musik:** Wenn du vorher Radio gehört hast, werden jetzt die Songs aus deiner Bibliothek abgespielt, statt zum vorherigen Sender zurückzukehren.
* **Hintergründe laden zuverlässiger:** Ambiente zeigt den bisherigen Hintergrund oder den Steam-Hintergrund weiter an, während ein Video oder Trailer lädt, und versucht es bei einem Fehler erneut. Einige Änderungen am Erscheinungsbild werden nicht mehr mit einem Theme verwechselt, das den Hintergrund ersetzt.
* **Du entscheidest, was aufgeräumt wird:** Spiele verschwinden nicht mehr aus der Bereinigung, wenn Panel nicht prüfen kann, ob ihre Daten gerade verwendet werden. Du kannst den Grund lesen und sie nach Bestätigung eines Hinweises trotzdem auswählen. Die Bestätigung ist nur einmal pro Sitzung nötig; danach bleibt die Erklärung beim Eintrag stehen.
* **Ein Diagramm, das Ruckler sichtbar macht:** Im HUD lässt sich jetzt ein Frametime-Diagramm einblenden. Es zeigt, wie lange jedes Bild braucht, und macht Spitzen leichter erkennbar. „Display server“ wird beim Abwählen korrekt ausgeblendet, und leere Trennlinien im horizontalen HUD entfallen.
* **Inventarschaltflächen bleiben erreichbar:** Die Detailfenster im Steam-Inventar bleiben auf dem Bildschirm, wenn sie größer werden. Passt nicht alles hinein, kannst du durch den Inhalt scrollen und die Schaltflächen mit dem Controller erreichen.
* **Probleme mit Ambiente melden:** Beim Senden eines Berichts kannst du jetzt Ambiente für Probleme mit Hintergründen, Musik oder Radio auswählen.

### Português (Brasil)

* **Suas músicas ao escolher Minha música:** Se você estava ouvindo rádio, agora as músicas da sua biblioteca começam a tocar em vez de voltar à estação anterior.
* **Carregamento melhor dos fundos:** O Ambiente mantém o fundo anterior ou o do Steam enquanto carrega um vídeo ou trailer e tenta novamente se houver uma falha. Algumas mudanças de aparência deixam de ser confundidas com um tema que substitui o fundo.
* **Você decide o que limpar:** Os jogos não somem mais da Limpeza quando o Panel não consegue verificar se os dados estão em uso. Você pode ler o motivo e selecioná-los mesmo assim depois de aceitar um aviso. Só precisa aceitar uma vez por sessão; depois, a explicação continua ao lado do item.
* **Um gráfico para identificar engasgos:** O HUD permite adicionar um gráfico de frametime, que mostra quanto tempo cada quadro leva e ajuda a perceber os picos. Desmarcar “Display server” também oculta a informação corretamente, e os separadores vazios do HUD horizontal foram removidos.
* **Os botões do inventário ficam ao alcance:** As fichas dos itens no inventário do Steam continuam dentro da tela quando aumentam. Se o conteúdo não couber inteiro, você pode rolar e chegar aos botões com o controle.
* **Relatar um problema do Ambiente:** Ao enviar um relatório, você já pode escolher Ambiente para problemas com fundos, música ou rádio.

### Français

* **Tes morceaux quand tu choisis Ma musique :** Si tu écoutais la radio, ce sont maintenant les morceaux de ta bibliothèque qui démarrent, au lieu de revenir à la station précédente.
* **Des fonds qui se chargent mieux :** Ambiance conserve le fond précédent ou celui de Steam pendant le chargement d'une vidéo ou d'une bande-annonce, et réessaie en cas d'échec. Certaines modifications d'apparence ne sont plus prises pour un thème qui remplace le fond.
* **Tu décides quoi nettoyer :** Les jeux ne disparaissent plus du Nettoyage lorsque Panel ne peut pas vérifier si leurs données sont utilisées. Tu peux lire la raison et les sélectionner quand même après avoir accepté un avertissement. Cette confirmation n'est demandée qu'une fois par session ; ensuite, l'explication reste à côté de l'entrée.
* **Un graphique pour repérer les saccades :** Tu peux ajouter au HUD un graphique de frametime, qui montre le temps nécessaire à chaque image et aide à repérer les pics. Décocher « Display server » masque correctement cette information, et les séparateurs vides du HUD horizontal ont été supprimés.
* **Les boutons de l'inventaire restent accessibles :** Les fiches des objets de l'inventaire Steam restent dans l'écran lorsqu'elles s'agrandissent. Si tout ne tient pas, tu peux faire défiler le contenu et atteindre les commandes à la manette.
* **Signaler un problème d'Ambiance :** Lorsque tu envoies un rapport, tu peux désormais choisir Ambiance pour les problèmes de fonds, de musique ou de radio.

## [0.82.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.81.3...panel-de-control-v0.82.0) (2026-11-02)

### Español

* **Los temas recuerdan tus ajustes:** Lo que personalizas en un tema, como el dock, los grupos o el orden de la biblioteca, ya no se pierde al reiniciar o apagar la consola.
* **Cerrar un juego que se ha quedado colgado:** Los temas pueden cerrar del todo un juego que no responde al salir, sin tener que reiniciar la consola.
* **Avisos de los temas early:** Si tienes un tema early y sale una versión nueva, su ficha te lo dice. Sin conexión, tus temas early siguen apareciendo y la página te avisa de que estás sin conexión en lugar de decir que no hay actualizaciones.

### English

* **Themes remember your settings:** What you customize in a theme, like the dock, groups or library order, is no longer lost when you restart or turn off the console.
* **Close a game that got stuck:** Themes can fully close a game that stops responding when you quit it, without restarting the console.
* **Early theme notices:** If you have an early theme and a new version comes out, its card tells you. Offline, your early themes still show up and the page tells you you're offline instead of saying there are no updates.

### Italiano

* **I temi ricordano le tue impostazioni:** Quello che personalizzi in un tema, come il dock, i gruppi o l'ordine della libreria, non si perde più quando riavvii o spegni la console.
* **Chiudere un gioco bloccato:** I temi possono chiudere del tutto un gioco che non risponde quando ne esci, senza dover riavviare la console.
* **Avvisi dei temi early:** Se hai un tema early ed esce una nuova versione, la sua scheda te lo dice. Senza connessione i tuoi temi early continuano a comparire e la pagina ti avvisa che sei offline invece di dire che non ci sono aggiornamenti.

### Deutsch

* **Themes merken sich deine Einstellungen:** Was du in einem Theme anpasst, etwa das Dock, die Gruppen oder die Reihenfolge der Bibliothek, geht beim Neustart oder Ausschalten der Konsole nicht mehr verloren.
* **Ein hängendes Spiel beenden:** Themes können ein Spiel, das beim Beenden nicht mehr reagiert, vollständig schließen, ohne dass du die Konsole neu starten musst.
* **Hinweise zu Early-Themes:** Wenn du ein Early-Theme hast und eine neue Version erscheint, zeigt es dir seine Karte an. Ohne Verbindung bleiben deine Early-Themes sichtbar und die Seite sagt dir, dass du offline bist, statt zu melden, dass es keine Updates gibt.

### Português (Brasil)

* **Os temas lembram seus ajustes:** O que você personaliza em um tema, como o dock, os grupos ou a ordem da biblioteca, não se perde mais ao reiniciar ou desligar o console.
* **Fechar um jogo travado:** Os temas podem fechar de vez um jogo que para de responder ao sair, sem precisar reiniciar o console.
* **Avisos dos temas early:** Se você tem um tema early e sai uma versão nova, o card dele avisa. Sem conexão, seus temas early continuam aparecendo e a página avisa que você está offline em vez de dizer que não há atualizações.

### Français

* **Les thèmes se souviennent de tes réglages :** Ce que tu personnalises dans un thème, comme le dock, les groupes ou l'ordre de la bibliothèque, ne se perd plus quand tu redémarres ou éteins la console.
* **Fermer un jeu bloqué :** Les thèmes peuvent fermer complètement un jeu qui ne répond plus quand tu le quittes, sans redémarrer la console.
* **Avis des thèmes early :** Si tu as un thème early et qu'une nouvelle version sort, sa fiche te le dit. Hors connexion, tes thèmes early restent visibles et la page t'indique que tu es hors ligne au lieu de dire qu'il n'y a pas de mise à jour.

## [0.81.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.81.2...panel-de-control-v0.81.3) (2026-11-02)


### Bug Fixes

* **theme:** read the theme accent once per quick access menu, not on every opening ([#1094](https://github.com/Hooandee/panel-de-control/issues/1094)) ([3458a30](https://github.com/Hooandee/panel-de-control/commit/3458a30966b2e2505763765424e54458cb73f20b))

## [0.81.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.81.1...panel-de-control-v0.81.2) (2026-10-30)


### Español

* **Radio más fiable:** Si el servicio de emisoras falla, Ambiente ya no te dice que no hay resultados. Lo vuelve a intentar solo y, si sigue sin responder, te deja un botón para reintentar sin perder tus filtros. Además ahora suenan más emisoras.
* **Mapa de emisoras con el mando:** Entras al mapa con A y sales con B, y moverte entre el mapa y los filtros funciona como esperas.

### English

* **More reliable radio:** If the station service fails, Ambient no longer tells you there are no results. It tries again on its own and, if it still doesn't answer, gives you a button to retry without losing your filters. More stations play now too.
* **Station map with the controller:** Press A to enter the map and B to leave it, and moving between the map and the filters works as you'd expect.

### Italiano

* **Radio più affidabile:** Se il servizio delle stazioni non risponde, Atmosfera non ti dice più che non ci sono risultati. Riprova da sola e, se ancora non risponde, ti lascia un pulsante per riprovare senza perdere i filtri. Inoltre ora si possono ascoltare più stazioni.
* **Mappa delle stazioni con il controller:** Entri nella mappa con A ed esci con B, e spostarti tra la mappa e i filtri funziona come ti aspetti.

### Deutsch

* **Zuverlässigeres Radio:** Wenn der Senderdienst ausfällt, zeigt Ambiente nicht mehr „keine Ergebnisse“ an. Es versucht es selbst noch einmal und bietet dir, falls weiterhin keine Antwort kommt, eine Schaltfläche zum erneuten Versuchen, ohne deine Filter zu verlieren. Außerdem laufen jetzt mehr Sender.
* **Senderkarte mit dem Controller:** Mit A gehst du in die Karte, mit B wieder heraus, und der Wechsel zwischen Karte und Filtern funktioniert wie erwartet.

### Português (Brasil)

* **Rádio mais confiável:** Se o serviço de estações falhar, o Ambiente não diz mais que não há resultados. Ele tenta de novo sozinho e, se continuar sem resposta, mostra um botão para tentar outra vez sem perder seus filtros. Além disso, agora tocam mais estações.
* **Mapa de estações no controle:** Você entra no mapa com A e sai com B, e passar do mapa para os filtros funciona como esperado.

### Français

* **Radio plus fiable :** Si le service des stations ne répond pas, Ambiance ne vous dit plus qu'il n'y a aucun résultat. Il réessaie tout seul et, s'il ne répond toujours pas, vous propose un bouton pour réessayer sans perdre vos filtres. Davantage de stations fonctionnent aussi.
* **Carte des stations à la manette :** Vous entrez dans la carte avec A et en sortez avec B, et passer de la carte aux filtres fonctionne comme prévu.

## [0.81.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.81.0...panel-de-control-v0.81.1) (2026-10-30)


### Español

* **La biblioteca de Ambiente ya no se encoge:** Al abrir la biblioteca de fotos, la ventana podía hacerse pequeña sola hasta desaparecer. Ahora se abre a su tamaño y se queda así.

### English

* **The Ambient library no longer shrinks:** Opening the photo library could make the window shrink by itself until it disappeared. It now opens at full size and stays that way.

### Italiano

* **La libreria di Atmosfera non si rimpicciolisce più:** Aprendo la libreria delle foto, la finestra poteva rimpicciolirsi da sola fino a sparire. Ora si apre a dimensione piena e resta così.

### Deutsch

* **Die Ambiente-Bibliothek schrumpft nicht mehr:** Beim Öffnen der Fotobibliothek konnte das Fenster von selbst immer kleiner werden, bis es verschwand. Jetzt öffnet es sich in voller Größe und bleibt so.

### Português (Brasil)

* **A biblioteca do Ambiente não encolhe mais:** Ao abrir a biblioteca de fotos, a janela podia encolher sozinha até sumir. Agora ela abre no tamanho certo e continua assim.

### Français

* **La bibliothèque d'Ambiance ne rétrécit plus :** En ouvrant la bibliothèque de photos, la fenêtre pouvait rétrécir toute seule jusqu'à disparaître. Elle s'ouvre maintenant en taille normale et le reste.

## [0.81.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.80.3...panel-de-control-v0.81.0) (2026-10-30)


### Español

* **Nueva sección Ambiente:** Pon tus fotos, tus vídeos o el arte de tus juegos de fondo en Inicio. Viene apagada, así que Steam se queda como siempre hasta que la actives.
* **Música y radio mientras juegas:** Escucha tu música, radios de todo el mundo, YouTube o Twitch con un mini reproductor que sigue sonando en partida y se maneja con el mando.
* **Cola de reproducción:** Añade canciones, carpetas, emisoras y enlaces, ordénalos a tu gusto y elige repetir o aleatorio. La cola se guarda aunque reinicies.
* **Enlaces desde el móvil:** Escanea un código QR con el móvil, pega los enlaces que quieras y entran directos en la cola.
* **Temas y fondo, sin pelearse:** Los temas compatibles pueden mostrar tu fondo o quedarse con el suyo. Si hay conflicto, Panel te pregunta una sola vez.

### English

* **New Ambient section:** Use your photos, your videos or your games' art as the Home background. It starts off, so Steam stays as it is until you turn it on.
* **Music and radio while you play:** Listen to your music, radio from around the world, YouTube or Twitch with a mini player that keeps playing in game and works with the controller.
* **Play queue:** Add songs, folders, stations and links, put them in any order and choose repeat or shuffle. The queue is kept after a restart.
* **Links from your phone:** Scan a QR code with your phone, paste as many links as you like and they go straight into the queue.
* **Themes and background get along:** Compatible themes can show your background or keep their own. If they clash, Panel asks you just once.

### Italiano

* **Nuova sezione Atmosfera:** Usa le tue foto, i tuoi video o le immagini dei tuoi giochi come sfondo della Home. Parte disattivata, quindi Steam resta com'è finché non la attivi.
* **Musica e radio mentre giochi:** Ascolta la tua musica, radio da tutto il mondo, YouTube o Twitch con un mini lettore che continua a suonare in partita e si usa con il controller.
* **Coda di riproduzione:** Aggiungi brani, cartelle, stazioni e link, mettili nell'ordine che vuoi e scegli ripetizione o casuale. La coda resta anche dopo un riavvio.
* **Link dal telefono:** Inquadra un codice QR con il telefono, incolla tutti i link che vuoi e finiscono subito in coda.
* **Temi e sfondo vanno d'accordo:** I temi compatibili possono mostrare il tuo sfondo o tenere il loro. Se c'è un conflitto, Panel te lo chiede una sola volta.

### Deutsch

* **Neuer Bereich Ambiente:** Nutze deine Fotos, Videos oder die Bilder deiner Spiele als Hintergrund der Startseite. Er ist anfangs aus, Steam bleibt also unverändert, bis du ihn einschaltest.
* **Musik und Radio beim Spielen:** Hör deine Musik, Radio aus aller Welt, YouTube oder Twitch mit einem Mini-Player, der im Spiel weiterläuft und sich mit dem Controller bedienen lässt.
* **Warteschlange:** Füge Songs, Ordner, Sender und Links hinzu, ordne sie, wie du willst, und wähle Wiederholen oder Zufall. Die Warteschlange bleibt auch nach einem Neustart erhalten.
* **Links vom Handy:** Scanne einen QR-Code mit dem Handy, füge so viele Links ein, wie du willst, und sie landen direkt in der Warteschlange.
* **Themes und Hintergrund vertragen sich:** Kompatible Themes können deinen Hintergrund zeigen oder ihren eigenen behalten. Gibt es einen Konflikt, fragt Panel dich nur einmal.

### Português (Brasil)

* **Nova seção Ambiente:** Use suas fotos, seus vídeos ou a arte dos seus jogos como fundo do Início. Ela vem desligada, então o Steam continua como sempre até você ativar.
* **Música e rádio enquanto você joga:** Ouça suas músicas, rádios do mundo todo, YouTube ou Twitch com um mini player que continua tocando no jogo e funciona com o controle.
* **Fila de reprodução:** Adicione músicas, pastas, estações e links, organize do seu jeito e escolha repetir ou aleatório. A fila fica salva mesmo depois de reiniciar.
* **Links pelo celular:** Escaneie um código QR com o celular, cole quantos links quiser e eles vão direto para a fila.
* **Temas e fundo sem briga:** Temas compatíveis podem mostrar o seu fundo ou manter o deles. Se houver conflito, o Panel pergunta uma única vez.

### Français

* **Nouvelle section Ambiance :** Mettez vos photos, vos vidéos ou les images de vos jeux en fond de l'Accueil. Elle est désactivée au départ, donc Steam reste tel quel tant que vous ne l'activez pas.
* **Musique et radio pendant vos parties :** Écoutez votre musique, des radios du monde entier, YouTube ou Twitch avec un mini-lecteur qui continue en jeu et se pilote à la manette.
* **File de lecture :** Ajoutez morceaux, dossiers, stations et liens, rangez-les comme vous voulez et choisissez répétition ou aléatoire. La file est conservée après un redémarrage.
* **Liens depuis le téléphone :** Scannez un code QR avec votre téléphone, collez autant de liens que vous voulez et ils arrivent directement dans la file.
* **Thèmes et fond s'entendent :** Les thèmes compatibles peuvent afficher votre fond ou garder le leur. En cas de conflit, Panel vous pose la question une seule fois.

## [0.80.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.80.2...panel-de-control-v0.80.3) (2026-10-30)


### Español

* **Steam ya no se cae en la beta:** Con el cliente beta de Steam, Panel podía tumbar toda la interfaz y dejar la pantalla de error de Decky al arrancar. Ahora Steam abre con normalidad y Panel funciona en el menú de acceso rápido.
* **Reportes después de un bloqueo:** Si la consola se queda congelada y hay que forzar el reinicio, Panel conserva lo que estaba pasando en los minutos anteriores (memoria, gráfica, juego y tema activos) y lo incluye en el siguiente reporte, para poder encontrar la causa.

### English

* **Steam no longer crashes on the beta:** On Steam's beta client, Panel could take down the whole interface and leave Decky's error screen on startup. Steam now opens normally and Panel works in the Quick Access menu.
* **Reports after a freeze:** If the device freezes and you have to force a restart, Panel keeps what was happening in the minutes before (memory, GPU, game and active theme) and includes it in the next report, so the cause can be found.

### Italiano

* **Steam non si blocca più con la beta:** Con il client beta di Steam, Panel poteva far cadere tutta l'interfaccia e lasciare la schermata di errore di Decky all'avvio. Ora Steam si apre normalmente e Panel funziona nel menu di accesso rapido.
* **Segnalazioni dopo un blocco:** Se la console si blocca e devi forzare il riavvio, Panel conserva quello che stava succedendo nei minuti precedenti (memoria, GPU, gioco e tema attivo) e lo include nella segnalazione successiva, così da trovarne la causa.

### Deutsch

* **Steam stürzt mit der Beta nicht mehr ab:** Mit dem Beta-Client von Steam konnte Panel die gesamte Oberfläche zum Absturz bringen und beim Start den Fehlerbildschirm von Decky hinterlassen. Jetzt startet Steam normal und Panel funktioniert im Schnellzugriffsmenü.
* **Berichte nach einem Einfrieren:** Wenn das Gerät einfriert und du einen Neustart erzwingen musst, behält Panel, was in den Minuten davor passiert ist (Speicher, GPU, Spiel und aktives Theme), und fügt es dem nächsten Bericht bei, damit sich die Ursache finden lässt.

### Português (Brasil)

* **O Steam não cai mais na beta:** Com o cliente beta do Steam, o Panel podia derrubar toda a interface e deixar a tela de erro do Decky ao iniciar. Agora o Steam abre normalmente e o Panel funciona no menu de acesso rápido.
* **Relatórios depois de um travamento:** Se o aparelho travar e for preciso forçar o reinício, o Panel guarda o que estava acontecendo nos minutos anteriores (memória, GPU, jogo e tema ativo) e inclui isso no próximo relatório, para que a causa possa ser encontrada.

### Français

* **Steam ne plante plus avec la bêta :** Avec le client bêta de Steam, Panel pouvait faire tomber toute l'interface et laisser l'écran d'erreur de Decky au démarrage. Steam s'ouvre maintenant normalement et Panel fonctionne dans le menu d'accès rapide.
* **Rapports après un blocage :** Si l'appareil se fige et qu'il faut forcer le redémarrage, Panel conserve ce qui se passait dans les minutes précédentes (mémoire, GPU, jeu et thème actif) et l'inclut dans le rapport suivant, pour pouvoir en trouver la cause.

## [0.80.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.80.1...panel-de-control-v0.80.2) (2026-10-29)

### Español

* **TDP en la ROG Xbox Ally X 20:** Panel controla el TDP de este modelo aunque tu kernel todavía no lo reconozca, respetando los mínimos de potencia del fabricante. Si el consumo supera el límite elegido, Panel intenta corregirlo y te avisa si no lo consigue.
* **Aviso de kernel sin soporte:** Potencia muestra un aviso, que puedes descartar, cuando el kernel aún no incluye los límites de potencia de tu máquina. Al actualizar a un kernel compatible, Panel pasa solo al método nuevo.

### English

* **TDP on the ROG Xbox Ally X 20:** Panel controls TDP on this model even when your kernel doesn't recognise it yet, keeping to the manufacturer's minimum power limits. If power draw goes above the chosen limit, Panel tries to correct it and lets you know if it can't.
* **Kernel support notice:** Power shows a dismissible notice when your kernel doesn't include your device's power limits yet. Once you update to a supported kernel, Panel switches to the new method on its own.

### Italiano

* **TDP sulla ROG Xbox Ally X 20:** Panel controlla il TDP di questo modello anche quando il tuo kernel non lo riconosce ancora, rispettando i limiti minimi di potenza del produttore. Se il consumo supera il limite scelto, Panel prova a correggerlo e ti avvisa se non ci riesce.
* **Avviso di kernel non supportato:** Potenza mostra un avviso, che puoi chiudere, quando il kernel non include ancora i limiti di potenza del tuo dispositivo. Quando aggiorni a un kernel compatibile, Panel passa da solo al nuovo metodo.

### Deutsch

* **TDP auf dem ROG Xbox Ally X 20:** Panel steuert die TDP dieses Modells, auch wenn dein Kernel es noch nicht erkennt, und hält dabei die Mindestleistungsgrenzen des Herstellers ein. Liegt der Verbrauch über dem gewählten Limit, versucht Panel das zu korrigieren und sagt dir Bescheid, wenn es nicht gelingt.
* **Hinweis zur Kernel-Unterstützung:** Leistung zeigt einen ausblendbaren Hinweis, solange dein Kernel die Leistungsgrenzen deines Geräts noch nicht enthält. Nach dem Update auf einen unterstützten Kernel wechselt Panel von selbst zur neuen Methode.

### Português (Brasil)

* **TDP no ROG Xbox Ally X 20:** O Panel controla o TDP deste modelo mesmo quando o seu kernel ainda não o reconhece, respeitando os limites mínimos de potência do fabricante. Se o consumo passar do limite escolhido, o Panel tenta corrigir e avisa se não conseguir.
* **Aviso de kernel sem suporte:** Potência mostra um aviso, que você pode dispensar, quando o kernel ainda não inclui os limites de potência do seu dispositivo. Ao atualizar para um kernel compatível, o Panel passa sozinho para o método novo.

### Français

* **TDP sur la ROG Xbox Ally X 20 :** Panel contrôle le TDP de ce modèle même lorsque votre noyau ne le reconnaît pas encore, en respectant les limites de puissance minimales du fabricant. Si la consommation dépasse la limite choisie, Panel tente de la corriger et vous prévient s'il n'y parvient pas.
* **Avis de noyau non pris en charge :** Puissance affiche un avis, que vous pouvez masquer, lorsque le noyau n'inclut pas encore les limites de puissance de votre appareil. Après la mise à jour vers un noyau compatible, Panel passe tout seul à la nouvelle méthode.

## [0.80.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.80.0...panel-de-control-v0.80.1) (2026-10-28)

### Español

* **TDP en Legion Go 2:** Mejoramos la recuperación cuando no se aplica el límite de potencia y evitamos dar por confirmado un cambio de perfil que no se ha realizado.
* **Reportes de TDP más útiles:** Los reportes incluyen más información sobre los fallos del control de potencia para facilitar su diagnóstico en todos los equipos.

### English

* **TDP on Legion Go 2:** Improved recovery when a power limit does not apply, and prevented Panel from confirming a profile change that did not take effect.
* **More useful TDP reports:** Reports include more information about power control failures to help diagnose problems across devices.

### Italiano

* **TDP su Legion Go 2:** Migliorato il recupero quando il limite di potenza non viene applicato. Panel non indica più come confermato un cambio di profilo che non è avvenuto.
* **Segnalazioni TDP più utili:** Le segnalazioni includono più informazioni sui problemi del controllo della potenza, per facilitarne la diagnosi su tutti i dispositivi.

### Deutsch

* **TDP auf Legion Go 2:** Die Wiederherstellung wurde verbessert, wenn ein Leistungslimit nicht übernommen wird. Panel bestätigt keinen Profilwechsel mehr, der nicht stattgefunden hat.
* **Aussagekräftigere TDP-Berichte:** Berichte enthalten mehr Informationen zu Fehlern bei der Leistungssteuerung, um die Diagnose auf allen Geräten zu erleichtern.

### Português (Brasil)

* **TDP no Legion Go 2:** Melhoramos a recuperação quando o limite de potência não é aplicado e evitamos confirmar uma mudança de perfil que não aconteceu.
* **Relatórios de TDP mais úteis:** Os relatórios incluem mais informações sobre falhas no controle de potência para facilitar o diagnóstico em todos os dispositivos.

### Français

* **TDP sur Legion Go 2 :** La récupération est améliorée lorsqu'une limite de puissance n'est pas appliquée. Panel ne confirme plus un changement de profil qui n'a pas eu lieu.
* **Des rapports TDP plus utiles :** Les rapports contiennent davantage d'informations sur les échecs du contrôle de puissance pour faciliter le diagnostic sur tous les appareils.

## [0.80.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.79.0...panel-de-control-v0.80.0) (2026-10-28)

### Español

* **Más posibilidades para los temas:** Ampliamos el soporte de personalización para que los temas puedan adaptar mejor los textos, controles y diálogos de Panel, además de ofrecer sus propias herramientas de edición.
* **Iconos con más vida:** Las secciones de Inicio estrenan iconos que se animan al seleccionarlos con el mando o pasar el cursor.
* **Cambio de idioma:** Puedes cambiar el idioma y seguir usando Panel con el mando sin tener que cerrarlo y volver a abrirlo.

### English

* **More room for theme customization:** Expanded theme support lets themes better adapt Panel's text, controls and dialogs, and offer their own editing tools.
* **Livelier icons:** Home sections have new icons that animate when selected with a controller or hovered over.
* **Language switching:** Change the language and keep using Panel with your controller without having to close and reopen it.

### Italiano

* **Più possibilità per i temi:** Il supporto alla personalizzazione si amplia: i temi possono adattare meglio testi, controlli e finestre di dialogo di Panel e offrire i propri strumenti di modifica.
* **Icone più vivaci:** Le sezioni della Home hanno nuove icone che si animano quando le selezioni con il controller o ci passi sopra con il cursore.
* **Cambio di lingua:** Puoi cambiare lingua e continuare a usare Panel con il controller senza doverlo chiudere e riaprire.

### Deutsch

* **Mehr Möglichkeiten für Themes:** Die erweiterte Theme-Unterstützung erlaubt eine bessere Anpassung von Texten, Bedienelementen und Dialogen in Panel sowie eigene Bearbeitungswerkzeuge.
* **Lebendigere Symbole:** Die Bereiche auf der Startseite haben neue Symbole, die sich bei Auswahl mit dem Controller oder beim Darüberfahren mit dem Mauszeiger bewegen.
* **Sprache wechseln:** Nach einem Sprachwechsel kannst du Panel direkt mit dem Controller weiter bedienen, ohne es schließen und erneut öffnen zu müssen.

### Português (Brasil)

* **Mais possibilidades para os temas:** Ampliamos o suporte à personalização para que os temas possam adaptar melhor os textos, controles e caixas de diálogo do Panel, além de oferecer suas próprias ferramentas de edição.
* **Ícones com mais vida:** As seções da tela inicial têm novos ícones que se animam ao selecioná-los com o controle ou passar o cursor sobre eles.
* **Troca de idioma:** Você pode mudar o idioma e continuar usando o Panel com o controle, sem precisar fechar e abrir de novo.

### Français

* **Plus de possibilités pour les thèmes :** La prise en charge de la personnalisation s'enrichit pour permettre aux thèmes de mieux adapter les textes, les commandes et les boîtes de dialogue de Panel, et de proposer leurs propres outils d'édition.
* **Des icônes plus vivantes :** Les sections de l'accueil ont de nouvelles icônes qui s'animent lorsque vous les sélectionnez à la manette ou les survolez avec le curseur.
* **Changement de langue :** Vous pouvez changer de langue et continuer à utiliser Panel à la manette sans devoir le fermer puis le rouvrir.

## [0.79.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.78.1...panel-de-control-v0.79.0) (2026-10-26)


### Español

* **Luz de la PS5:** Elige el efecto de la luz de la consola desde Sistema, con su color de muestra. Los animados se repiten solos y la luz se mantiene al reiniciar.
* **Temperaturas y protección en la PS5:** Sistema enseña la temperatura del chip y del SSD con su gráfica. Si el chip se calienta demasiado, el ventilador se pone al máximo hasta que baja, y si quieres la consola pita para avisarte.
* **PS5 más fiable:** La temperatura del ventilador que elijas se recupera sola al arrancar, y Frecuencia de GPU avisa cuando el Turbo boost no deja respetar su límite.
* **Foco al abrir Panel:** Si lo abres directamente en una sección, el mando ya entra en ella.

### English

* **PS5 light:** Pick the console light effect from System, with a colour preview. Animated ones keep repeating and the light stays after a restart.
* **PS5 temperatures and protection:** System shows the chip and SSD temperature with a chart. If the chip gets too hot, the fan goes to maximum until it cools down, and the console can beep to let you know.
* **More reliable PS5:** The fan temperature you pick comes back on its own at startup, and GPU frequency warns when Turbo boost keeps its limit from holding.
* **Focus when opening Panel:** If you open it straight into a section, the controller lands inside it.

### Italiano

* **Luce della PS5:** Scegli l'effetto della luce della console da Sistema, con l'anteprima del colore. Quelli animati si ripetono da soli e la luce resta dopo un riavvio.
* **Temperature e protezione sulla PS5:** Sistema mostra la temperatura del chip e dell'SSD con il grafico. Se il chip si scalda troppo, la ventola va al massimo finché non scende, e se vuoi la console emette un bip per avvisarti.
* **PS5 più affidabile:** La temperatura della ventola che scegli torna da sola all'avvio, e Frequenza GPU avvisa quando il Turbo boost non lascia rispettare il suo limite.
* **Focus all'apertura di Panel:** Se lo apri direttamente in una sezione, il controller entra già lì.

### Deutsch

* **PS5-Licht:** Wähle den Lichteffekt der Konsole unter System, mit Farbvorschau. Animierte Effekte wiederholen sich von selbst, und das Licht bleibt nach einem Neustart.
* **Temperaturen und Schutz auf der PS5:** System zeigt die Temperatur von Chip und SSD mit Verlauf. Wird der Chip zu heiß, läuft der Lüfter auf Maximum, bis er abkühlt, und auf Wunsch piept die Konsole zur Warnung.
* **Zuverlässigere PS5:** Die gewählte Lüftertemperatur wird beim Start von selbst wiederhergestellt, und GPU-Takt weist darauf hin, wenn Turbo-Boost das Limit aushebelt.
* **Fokus beim Öffnen von Panel:** Öffnest du es direkt in einem Bereich, landet der Controller gleich darin.

### Português (Brasil)

* **Luz do PS5:** Escolha o efeito da luz do console em Sistema, com a cor de amostra. Os animados se repetem sozinhos e a luz continua depois de reiniciar.
* **Temperaturas e proteção no PS5:** Sistema mostra a temperatura do chip e do SSD com gráfico. Se o chip esquentar demais, a ventoinha vai ao máximo até baixar, e se você quiser o console apita para avisar.
* **PS5 mais confiável:** A temperatura da ventoinha que você escolher volta sozinha ao iniciar, e Frequência da GPU avisa quando o Turbo boost impede que o limite seja respeitado.
* **Foco ao abrir o Panel:** Se você abrir direto em uma seção, o controle já entra nela.

### Français

* **Lumière de la PS5 :** Choisissez l'effet de la lumière de la console depuis Système, avec un aperçu de la couleur. Les effets animés se répètent tout seuls et la lumière reste après un redémarrage.
* **Températures et protection sur la PS5 :** Système affiche la température de la puce et du SSD avec un graphique. Si la puce chauffe trop, le ventilateur passe au maximum jusqu'à ce qu'elle refroidisse, et la console peut émettre un bip pour vous prévenir.
* **PS5 plus fiable :** La température du ventilateur que vous choisissez revient d'elle-même au démarrage, et Fréquence du GPU prévient quand le Turbo Boost empêche de respecter sa limite.
* **Focus à l'ouverture de Panel :** Si vous l'ouvrez directement dans une section, la manette arrive dedans.

## [0.78.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.78.0...panel-de-control-v0.78.1) (2026-10-26)


### Español

* **PlayStation 5:** La temperatura del chip aparece una sola vez en Ventiladores. Mandos explica que la consola no tiene controles integrados y que los mandos conectados se configuran en Steam Input. Potencia muestra el uso de la gráfica en directo.

### English

* **PlayStation 5:** The chip temperature appears only once in Fans. Controllers explains that the console has no built-in controls and that connected controllers are set up in Steam Input. Power shows the live graphics usage.

### Italiano

* **PlayStation 5:** La temperatura del chip compare una sola volta in Ventole. Controller spiega che la console non ha comandi integrati e che i controller collegati si configurano in Steam Input. Potenza mostra l'uso della grafica in tempo reale.

### Deutsch

* **PlayStation 5:** Die Chiptemperatur erscheint unter Lüfter nur noch einmal. Controller erklärt, dass die Konsole keine eingebauten Bedienelemente hat und angeschlossene Controller in Steam Input eingerichtet werden. Leistung zeigt die Grafikauslastung live.

### Português (Brasil)

* **PlayStation 5:** A temperatura do chip aparece uma só vez em Ventoinhas. Controles explica que o console não tem controles integrados e que os controles conectados são configurados no Steam Input. Potência mostra o uso da placa de vídeo em tempo real.

### Français

* **PlayStation 5 :** La température de la puce n'apparaît plus qu'une fois dans Ventilateurs. Manettes explique que la console n'a pas de commandes intégrées et que les manettes connectées se configurent dans Steam Input. Puissance affiche l'utilisation de la carte graphique en direct.

## [0.78.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.77.0...panel-de-control-v0.78.0) (2026-10-26)


### Español

* **PlayStation 5 con Linux:** Panel reconoce la PS5 y le da su propia experiencia. Controla la velocidad de la gráfica, muestra la temperatura del chip y permite elegir la temperatura que el ventilador mantiene, con cuatro modos o a mano. Potencia ya no ofrece un TDP que la consola no admite y explica cómo gastar menos desde Sistema.

### English

* **PlayStation 5 running Linux:** Panel recognizes the PS5 and gives it its own experience. It controls the graphics speed, shows the chip temperature and lets you choose the temperature the fan holds, with four modes or by hand. Power no longer offers a TDP the console doesn't support and explains how to use less power from System.

### Italiano

* **PlayStation 5 con Linux:** Panel riconosce la PS5 e le offre un'esperienza su misura. Controlla la velocità della grafica, mostra la temperatura del chip e ti permette di scegliere la temperatura che la ventola mantiene, con quattro modalità o a mano. Potenza non offre più un TDP che la console non supporta e spiega come consumare meno da Sistema.

### Deutsch

* **PlayStation 5 mit Linux:** Panel erkennt die PS5 und bietet ihr eine eigene Oberfläche. Es steuert die Grafikgeschwindigkeit, zeigt die Chiptemperatur und lässt dich die Temperatur wählen, die der Lüfter hält, mit vier Modi oder von Hand. Leistung bietet keine TDP mehr an, die die Konsole nicht unterstützt, und erklärt, wie du unter System Strom sparst.

### Português (Brasil)

* **PlayStation 5 com Linux:** O Panel reconhece o PS5 e oferece uma experiência própria para ele. Controla a velocidade da placa de vídeo, mostra a temperatura do chip e deixa você escolher a temperatura que a ventoinha mantém, com quatro modos ou à mão. Potência não oferece mais um TDP que o console não aceita e explica como gastar menos em Sistema.

### Français

* **PlayStation 5 sous Linux :** Panel reconnaît la PS5 et lui offre sa propre expérience. Il contrôle la vitesse de la carte graphique, affiche la température de la puce et vous laisse choisir la température que le ventilateur maintient, avec quatre modes ou à la main. Puissance ne propose plus un TDP que la console ne prend pas en charge et explique comment consommer moins depuis Système.

## [0.77.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.76.0...panel-de-control-v0.77.0) (2026-10-26)


### Español

* **Editor de portadas para Duo:** Elige la imagen de cada juego en el Inicio, su encuadre y si muestra logo y título, para todos los juegos o solo para uno. Está en las opciones del juego y en los detalles de Duo.
* **Perfiles de Steam:** Abrir los controles de rendimiento ya no cambia el perfil activo del juego en Steam. Cada juego usa los ajustes de Steam hasta que elijas «Gestionar desde PDC».
* **Ajustes de rendimiento:** FPS y frecuencia en un solo control. «Restablecer ajustes» también restablece el TDP y la GPU.
* **Otros gestores de potencia:** Si SteamOS Manager u otro gestor también controla el TDP, Panel de Control te avisa y te deja cederle el control.

### English

* **Cover editor for Duo:** Choose each game's image on the Home screen, its framing and whether it shows the logo and title, for every game or just one. It's in the game's options and in Duo's details.
* **Steam profiles:** Opening the performance controls no longer switches the game's active profile in Steam. Each game uses Steam's settings until you choose "Manage with PDC".
* **Performance settings:** FPS and refresh rate in a single control. "Reset settings" also resets TDP and GPU.
* **Other power managers:** If SteamOS Manager or another manager also controls TDP, Panel de Control tells you and lets you hand control over to it.

### Italiano

* **Editor delle copertine per Duo:** Scegli l'immagine di ogni gioco nella Home, la sua inquadratura e se mostra logo e titolo, per tutti i giochi o solo per uno. Lo trovi nelle opzioni del gioco e nei dettagli di Duo.
* **Profili di Steam:** Aprire i controlli delle prestazioni non cambia più il profilo attivo del gioco in Steam. Ogni gioco usa le impostazioni di Steam finché non scegli «Gestisci con PDC».
* **Impostazioni delle prestazioni:** FPS e frequenza in un solo controllo. «Ripristina impostazioni» ripristina anche TDP e GPU.
* **Altri gestori di potenza:** Se SteamOS Manager o un altro gestore controlla anche il TDP, Panel de Control ti avvisa e ti permette di lasciargli il controllo.

### Deutsch

* **Cover-Editor für Duo:** Wähle für jedes Spiel auf dem Startbildschirm das Bild, den Ausschnitt und ob Logo und Titel angezeigt werden, für alle Spiele oder nur eines. Du findest ihn in den Spieloptionen und in den Details von Duo.
* **Steam-Profile:** Das Öffnen der Leistungseinstellungen wechselt nicht mehr das aktive Spielprofil in Steam. Jedes Spiel nutzt die Steam-Einstellungen, bis du „Mit PDC verwalten“ wählst.
* **Leistungseinstellungen:** FPS und Bildwiederholrate in einem Regler. „Einstellungen zurücksetzen“ setzt auch TDP und GPU zurück.
* **Andere Energieverwaltungen:** Wenn SteamOS Manager oder eine andere Verwaltung ebenfalls die TDP steuert, weist Panel de Control darauf hin und lässt dich die Steuerung abgeben.

### Português (Brasil)

* **Editor de capas para o Duo:** Escolha a imagem de cada jogo no Início, o enquadramento e se ela mostra o logo e o título, para todos os jogos ou só para um. Fica nas opções do jogo e nos detalhes do Duo.
* **Perfis do Steam:** Abrir os controles de desempenho não troca mais o perfil ativo do jogo no Steam. Cada jogo usa as configurações do Steam até você escolher «Gerenciar pelo PDC».
* **Configurações de desempenho:** FPS e taxa de atualização em um só controle. «Redefinir ajustes» também redefine o TDP e a GPU.
* **Outros gerenciadores de energia:** Se o SteamOS Manager ou outro gerenciador também controla o TDP, o Panel de Control avisa e deixa você passar o controle para ele.

### Français

* **Éditeur de jaquettes pour Duo :** Choisissez l'image de chaque jeu sur l'accueil, son cadrage et si elle affiche le logo et le titre, pour tous les jeux ou un seul. Il se trouve dans les options du jeu et dans les détails de Duo.
* **Profils Steam :** Ouvrir les réglages de performances ne change plus le profil actif du jeu dans Steam. Chaque jeu utilise les réglages de Steam jusqu'à ce que vous choisissiez « Gérer avec PDC ».
* **Réglages de performances :** FPS et fréquence dans un seul contrôle. « Réinitialiser les réglages » réinitialise aussi le TDP et le GPU.
* **Autres gestionnaires d'énergie :** Si SteamOS Manager ou un autre gestionnaire contrôle aussi le TDP, Panel de Control vous prévient et vous laisse lui céder le contrôle.

## [0.76.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.75.3...panel-de-control-v0.76.0) (2026-10-23)


### Español

* **Panel en Windows (early access):** Panel ya funciona en Windows como widget de Xbox Game Bar, con instalador propio. Por ahora muestra la información de la máquina e instala temas de Steam sin CSS Loader. Si algo no funciona como esperabas, puedes enviar un reporte desde los ajustes.

### English

* **Panel on Windows (early access):** Panel now runs on Windows as an Xbox Game Bar widget, with its own installer. For now it shows your device's info and installs Steam themes without CSS Loader. If something doesn't work as expected, you can send a report from the settings.

### Italiano

* **Panel su Windows (early access):** Panel ora funziona su Windows come widget di Xbox Game Bar, con un proprio programma di installazione. Per ora mostra le informazioni del dispositivo e installa temi di Steam senza CSS Loader. Se qualcosa non funziona come previsto, puoi inviare una segnalazione dalle impostazioni.

### Deutsch

* **Panel unter Windows (Early Access):** Panel läuft jetzt unter Windows als Widget der Xbox Game Bar, mit eigenem Installationsprogramm. Vorerst zeigt es die Infos deines Geräts und installiert Steam-Themes ohne CSS Loader. Wenn etwas nicht wie erwartet funktioniert, kannst du in den Einstellungen einen Bericht senden.

### Português (Brasil)

* **Panel no Windows (acesso antecipado):** O Panel agora funciona no Windows como widget da Xbox Game Bar, com instalador próprio. Por enquanto, ele mostra as informações do aparelho e instala temas do Steam sem o CSS Loader. Se algo não funcionar como esperado, você pode enviar um relatório pelas configurações.

### Français

* **Panel sur Windows (accès anticipé) :** Panel fonctionne désormais sur Windows comme widget de la Xbox Game Bar, avec son propre programme d'installation. Pour l'instant, il affiche les informations de l'appareil et installe des thèmes Steam sans CSS Loader. Si quelque chose ne fonctionne pas comme prévu, vous pouvez envoyer un rapport depuis les paramètres.

## [0.75.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.75.2...panel-de-control-v0.75.3) (2026-10-23)


### Español

* **Cierre de Panel:** A veces Panel seguía consumiendo CPU después de actualizarlo o de perder la conexión con Decky. He corregido el fallo para que se cierre correctamente.
* **La opción de FSR 4:** Algunas versiones de Proton no se detectaban bien y la opción no aparecía. He corregido esa detección. Además, en equipos RDNA3 y RDNA4, si no puedes activar FSR 4, ahora verás el motivo en los ajustes del juego.

### English

* **Closing Panel:** Panel could sometimes keep using CPU after an update or after losing its connection to Decky. I've fixed this so it shuts down properly.
* **The FSR 4 option:** Some Proton builds weren't detected correctly, leaving the option missing. I've fixed that detection. On RDNA3 and RDNA4 devices, the game settings now also explain why FSR 4 can't be enabled.

### Italiano

* **Chiusura di Panel:** A volte Panel continuava a consumare CPU dopo un aggiornamento o dopo aver perso la connessione con Decky. Ho corretto il problema perché si chiuda correttamente.
* **L'opzione FSR 4:** Alcune versioni di Proton non venivano riconosciute e l'opzione non compariva. Ho corretto il rilevamento. Inoltre, sui dispositivi RDNA3 e RDNA4, se non puoi attivare FSR 4, ora trovi il motivo nelle impostazioni del gioco.

### Deutsch

* **Panel beenden:** Manchmal verbrauchte Panel nach einem Update oder einem Verbindungsabbruch zu Decky weiter CPU-Leistung. Ich habe den Fehler behoben, sodass Panel sich ordnungsgemäß beendet.
* **Die Option für FSR 4:** Manche Proton-Versionen wurden nicht richtig erkannt, sodass die Option fehlte. Ich habe die Erkennung korrigiert. Auf RDNA3- und RDNA4-Geräten steht jetzt außerdem in den Spieleinstellungen, warum sich FSR 4 nicht aktivieren lässt.

### Português (Brasil)

* **Fechamento do Panel:** Às vezes, o Panel continuava consumindo CPU depois de uma atualização ou de perder a conexão com o Decky. Corrigi o problema para que ele feche corretamente.
* **A opção de FSR 4:** Algumas versões do Proton não eram reconhecidas e a opção não aparecia. Corrigi essa detecção. Além disso, em aparelhos RDNA3 e RDNA4, se não for possível ativar o FSR 4, as configurações do jogo agora mostram o motivo.

### Français

* **Fermeture de Panel :** Parfois, Panel continuait à utiliser le processeur après une mise à jour ou une perte de connexion avec Decky. J’ai corrigé le problème pour qu'il se ferme correctement.
* **L'option FSR 4 :** Certaines versions de Proton étaient mal détectées et l'option n'apparaissait pas. J’ai corrigé cette détection. Sur les appareils RDNA3 et RDNA4, si vous ne pouvez pas activer FSR 4, les paramètres du jeu en indiquent désormais la raison.

## [0.75.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.75.1...panel-de-control-v0.75.2) (2026-10-21)


### Español

* **TDP en la OneXPlayer F1, la OneXFly Apex y otras portátiles:** Con algunos kernels recientes el sistema no deja leer los límites de potencia, y en la F1 con Bazzite el control de TDP desaparecía sin más. Ahora sigue funcionando por otra vía y Panel comprueba con el consumo real del procesador que el límite se cumple. Lo mismo vale para la OneXPlayer Super X, la ROG Flow Z13 y la AYANEO 3.
* **La OneXFly Apex respeta el TDP:** En CachyOS la Apex podía gastar mucho más de lo elegido, hasta 70 W con 30 W puestos. Ahora usa la vía que sí respeta el límite y, si alguna vez el consumo se pasa, Panel lo vuelve a aplicar o cambia de vía por su cuenta.
* **Auto-TDP en más máquinas:** Esas mismas portátiles ya pueden usar el Auto-TDP.
* **El Auto-TDP ya no se apaga solo:** Si dejaba de estar disponible un momento, se desactivaba en el perfil y había que volver a encenderlo. Ahora se conserva y vuelve en cuanto se puede. El TDP también se recupera solo en algunos casos en los que antes se quedaba bloqueado hasta reiniciar.

### English

* **TDP on the OneXPlayer F1, the OneXFly Apex and other handhelds:** Some recent kernels don't let the system read the power limits, and on the F1 with Bazzite TDP control simply disappeared. It now keeps working through another route, and Control Panel checks the processor's actual power draw to make sure the limit holds. The same applies to the OneXPlayer Super X, the ROG Flow Z13 and the AYANEO 3.
* **The OneXFly Apex respects its TDP:** On CachyOS the Apex could draw far more than the chosen limit, up to 70 W with 30 W set. It now uses the route that actually respects the limit and, if power ever goes over, Control Panel applies it again or switches route on its own.
* **Auto-TDP on more devices:** Those same handhelds can now use Auto-TDP.
* **Auto-TDP no longer turns itself off:** When it was briefly unavailable, it got switched off in the profile and had to be turned back on. It now stays on and comes back as soon as it can. TDP also recovers on its own in a few cases where it used to stay stuck until a restart.

### Italiano

* **TDP su OneXPlayer F1, OneXFly Apex e altre console portatili:** Con alcuni kernel recenti il sistema non permette di leggere i limiti di potenza e sulla F1 con Bazzite il controllo del TDP spariva del tutto. Ora continua a funzionare per un'altra via e Pannello di controllo verifica con il consumo reale del processore che il limite venga rispettato. Lo stesso vale per OneXPlayer Super X, ROG Flow Z13 e AYANEO 3.
* **La OneXFly Apex rispetta il TDP:** Su CachyOS la Apex poteva consumare molto più del valore scelto, fino a 70 W con 30 W impostati. Ora usa la via che rispetta davvero il limite e, se il consumo lo supera, Pannello di controllo lo riapplica o cambia via da solo.
* **Auto-TDP su più dispositivi:** Queste stesse console portatili ora possono usare l'Auto-TDP.
* **L'Auto-TDP non si spegne più da solo:** Se per un momento non era disponibile, veniva disattivato nel profilo e bisognava riattivarlo. Ora resta attivo e torna appena possibile. Inoltre il TDP si ripristina da solo in alcuni casi in cui prima restava bloccato fino al riavvio.

### Deutsch

* **TDP auf OneXPlayer F1, OneXFly Apex und anderen Handhelds:** Bei einigen neueren Kerneln lässt das System die Leistungsgrenzen nicht auslesen, und auf der F1 mit Bazzite verschwand die TDP-Steuerung einfach. Sie funktioniert jetzt über einen anderen Weg weiter, und das Kontrollzentrum prüft anhand des tatsächlichen Verbrauchs des Prozessors, ob die Grenze eingehalten wird. Das gilt auch für OneXPlayer Super X, ROG Flow Z13 und AYANEO 3.
* **Die OneXFly Apex hält ihren TDP ein:** Unter CachyOS konnte die Apex deutlich mehr verbrauchen als eingestellt, bis zu 70 W bei 30 W. Jetzt nutzt sie den Weg, der die Grenze wirklich einhält, und wenn der Verbrauch doch darüber liegt, setzt das Kontrollzentrum sie erneut oder wechselt selbstständig den Weg.
* **Auto-TDP auf mehr Geräten:** Dieselben Handhelds können jetzt Auto-TDP nutzen.
* **Auto-TDP schaltet sich nicht mehr selbst ab:** War es kurz nicht verfügbar, wurde es im Profil deaktiviert und musste wieder eingeschaltet werden. Jetzt bleibt es aktiv und kommt zurück, sobald es geht. Außerdem erholt sich der TDP in einigen Fällen selbst, in denen er früher bis zum Neustart hängen blieb.

### Português (Brasil)

* **TDP no OneXPlayer F1, no OneXFly Apex e em outros portáteis:** Com alguns kernels recentes o sistema não deixa ler os limites de potência, e no F1 com Bazzite o controle de TDP simplesmente sumia. Agora ele continua funcionando por outro caminho, e o Painel de Controle confere pelo consumo real do processador que o limite está sendo respeitado. O mesmo vale para o OneXPlayer Super X, o ROG Flow Z13 e o AYANEO 3.
* **O OneXFly Apex respeita o TDP:** No CachyOS o Apex podia consumir muito mais do que o escolhido, até 70 W com 30 W definidos. Agora ele usa o caminho que realmente respeita o limite e, se o consumo passar, o Painel de Controle aplica de novo ou troca de caminho sozinho.
* **Auto-TDP em mais aparelhos:** Esses mesmos portáteis agora podem usar o Auto-TDP.
* **O Auto-TDP não desliga mais sozinho:** Quando ficava indisponível por um instante, ele era desativado no perfil e era preciso ligá-lo de novo. Agora ele continua ativo e volta assim que possível. O TDP também se recupera sozinho em alguns casos em que antes ficava travado até reiniciar.

### Français

* **TDP sur la OneXPlayer F1, la OneXFly Apex et d'autres consoles portables :** Avec certains noyaux récents, le système ne permet pas de lire les limites de puissance, et sur la F1 sous Bazzite le contrôle du TDP disparaissait purement et simplement. Il continue désormais de fonctionner par une autre voie, et le Centre de contrôle vérifie avec la consommation réelle du processeur que la limite est respectée. C'est aussi le cas pour la OneXPlayer Super X, la ROG Flow Z13 et la AYANEO 3.
* **La OneXFly Apex respecte son TDP :** Sous CachyOS, l'Apex pouvait consommer bien plus que la valeur choisie, jusqu'à 70 W pour 30 W réglés. Elle utilise maintenant la voie qui respecte vraiment la limite et, si la consommation la dépasse, le Centre de contrôle la réapplique ou change de voie tout seul.
* **Auto-TDP sur plus d'appareils :** Ces mêmes consoles portables peuvent maintenant utiliser l'Auto-TDP.
* **L'Auto-TDP ne se désactive plus tout seul :** Quand il était brièvement indisponible, il se désactivait dans le profil et il fallait le rallumer. Il reste maintenant actif et revient dès que possible. Le TDP se rétablit aussi tout seul dans certains cas où il restait bloqué jusqu'au redémarrage.

## [0.75.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.75.0...panel-de-control-v0.75.1) (2026-10-21)


### Español

* **Actualizar Panel de Control:** Al actualizar o reinstalar Panel de Control, la consola podía quedarse congelada hasta tener que apagarla a la fuerza. Ya no pasa: Panel se cierra limpio al actualizarse y, si Decky se cae, se apaga solo en vez de quedarse consumiendo memoria.

### English

* **Updating Control Panel:** Updating or reinstalling Control Panel could freeze the handheld until it had to be forced off. That no longer happens: Control Panel now closes cleanly when it updates and, if Decky crashes, it shuts itself down instead of eating memory.

### Italiano

* **Aggiornare Pannello di controllo:** Aggiornando o reinstallando Pannello di controllo, la console poteva bloccarsi fino a doverla spegnere a forza. Ora non succede più: Pannello di controllo si chiude correttamente quando si aggiorna e, se Decky si blocca, si spegne da solo invece di continuare a consumare memoria.

### Deutsch

* **Kontrollzentrum aktualisieren:** Beim Aktualisieren oder Neuinstallieren des Kontrollzentrums konnte das Gerät einfrieren, bis es hart ausgeschaltet werden musste. Das passiert nicht mehr: Das Kontrollzentrum beendet sich beim Update sauber und schaltet sich selbst ab, wenn Decky abstürzt, statt weiter Speicher zu belegen.

### Português (Brasil)

* **Atualizar o Painel de Controle:** Ao atualizar ou reinstalar o Painel de Controle, o console podia travar até ser preciso desligá-lo à força. Isso não acontece mais: o Painel de Controle agora fecha corretamente ao se atualizar e, se o Decky travar, ele se desliga sozinho em vez de continuar consumindo memória.

### Français

* **Mettre à jour le Centre de contrôle :** En mettant à jour ou en réinstallant le Centre de contrôle, la console pouvait se figer jusqu'à devoir être éteinte de force. Ce n'est plus le cas : le Centre de contrôle se ferme proprement lors de sa mise à jour et, si Decky plante, il s'arrête tout seul au lieu de continuer à consommer de la mémoire.

## [0.75.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.74.1...panel-de-control-v0.75.0) (2026-10-21)


### Español

* **Idiomas:** Panel de Control ya está en francés. Puedes elegirlo en Ajustes, y en las instalaciones nuevas se pone solo si tienes Steam en francés.

### English

* **Languages:** Control Panel is now available in French. You can pick it in Settings, and new installs switch to it automatically when Steam is set to French.

### Italiano

* **Lingue:** Pannello di controllo ora è disponibile in francese. Puoi sceglierlo nelle Impostazioni e, nelle nuove installazioni, si attiva da solo se Steam è in francese.

### Deutsch

* **Sprachen:** Das Kontrollzentrum gibt es jetzt auch auf Französisch. Du kannst es in den Einstellungen auswählen, und bei neuen Installationen wird es automatisch aktiviert, wenn Steam auf Französisch eingestellt ist.

### Português (Brasil)

* **Idiomas:** O Painel de Controle agora está disponível em francês. Você pode escolhê-lo nas Configurações e, em novas instalações, ele é ativado automaticamente se o Steam estiver em francês.

### Français

* **Langues :** Le Centre de contrôle est désormais disponible en français. Vous pouvez le choisir dans les Paramètres, et sur une nouvelle installation il s'active tout seul si Steam est en français.

## [0.74.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.74.0...panel-de-control-v0.74.1) (2026-10-19)


### Español

* **TDP en la Legion Go S:** En algunas Go S el control de TDP podía quedarse como no disponible durante horas tras arrancar en modo de bajo consumo. Ahora se recupera solo y el TDP vuelve a poder ajustarse.

### English

* **TDP on the Legion Go S:** On some Go S units, TDP control could stay unavailable for hours after starting in low power mode. It now recovers on its own and TDP can be adjusted again.

### Italiano

* **TDP sulla Legion Go S:** Su alcune Go S il controllo del TDP poteva restare non disponibile per ore dopo l'avvio in modalità a basso consumo. Ora si ripristina da solo e il TDP torna regolabile.

### Deutsch

* **TDP auf dem Legion Go S:** Auf einigen Go S konnte die TDP-Steuerung nach dem Start im Energiesparmodus stundenlang nicht verfügbar sein. Sie erholt sich jetzt von selbst und der TDP lässt sich wieder einstellen.

### Português (Brasil)

* **TDP no Legion Go S:** Em alguns Go S, o controle de TDP podia ficar indisponível por horas depois de iniciar no modo de baixo consumo. Agora ele se recupera sozinho e o TDP volta a poder ser ajustado.

### Français

* **TDP sur la Legion Go S :** Sur certaines Go S, le contrôle du TDP pouvait rester indisponible pendant des heures après un démarrage en mode économie d'énergie. Il se rétablit désormais tout seul et le TDP redevient réglable.

## [0.74.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.73.0...panel-de-control-v0.74.0) (2026-10-19)


### Español

* **Temas:** La lista es más limpia, con una sola línea por tema y una portada nueva para Duo. Los ajustes de los temas en acceso anticipado ya se guardan.

### English

* **Themes:** The list is cleaner, with one line per theme and a new cover for Duo. Settings of early access themes now save.

### Italiano

* **Temi:** L'elenco è più pulito, con una sola riga per tema e una nuova copertina per Duo. Le impostazioni dei temi in accesso anticipato ora vengono salvate.

### Deutsch

* **Themes:** Die Liste ist aufgeräumter, mit einer Zeile pro Theme und einem neuen Cover für Duo. Einstellungen von Early-Access-Themes werden jetzt gespeichert.

### Português (Brasil)

* **Temas:** A lista ficou mais limpa, com uma linha por tema e uma capa nova para o Duo. Os ajustes dos temas em acesso antecipado agora são salvos.

### Français

* **Thèmes :** La liste est plus épurée, avec une seule ligne par thème et un nouveau visuel pour Duo. Les réglages des thèmes en accès anticipé sont désormais enregistrés.

## [0.73.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.72.0...panel-de-control-v0.73.0) (2026-10-18)


### Español

* **Temas:** Todo listo por dentro para la llegada de Duo, el nuevo tema que está al caer.

### English

* **Themes:** Everything is ready under the hood for Duo, the new theme coming soon.

### Italiano

* **Temi:** Tutto pronto dietro le quinte per Duo, il nuovo tema in arrivo a breve.

### Deutsch

* **Themes:** Unter der Haube ist alles bereit für Duo, das neue Theme, das bald erscheint.

### Português (Brasil)

* **Temas:** Tudo pronto nos bastidores para a chegada do Duo, o novo tema que vem aí.

## [0.72.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.71.0...panel-de-control-v0.72.0) (2026-10-17)


### Español

* **HDR en la AYN Odin 3:** La pantalla OLED de la Odin 3 soporta HDR, pero Panel no mostraba su bloque. Ahora aparece en Pantalla y puedes activarlo para jugar en HDR en los juegos compatibles.

### English

* **HDR on the AYN Odin 3:** The Odin 3's OLED screen supports HDR, but Panel kept its block hidden. It now shows up under Display and you can turn it on to play in HDR in supported games.

### Italiano

* **HDR sulla AYN Odin 3:** Lo schermo OLED della Odin 3 supporta l'HDR, ma Panel nascondeva il suo blocco. Ora compare in Schermo e puoi attivarlo per giocare in HDR nei giochi compatibili.

### Deutsch

* **HDR auf der AYN Odin 3:** Der OLED-Bildschirm der Odin 3 unterstützt HDR, aber Panel hat den Block dafür versteckt. Jetzt erscheint er unter Bildschirm und du kannst ihn einschalten, um unterstützte Spiele in HDR zu spielen.

### Português (Brasil)

* **HDR no AYN Odin 3:** A tela OLED do Odin 3 suporta HDR, mas o Panel escondia o bloco dele. Agora ele aparece em Tela e você pode ativar para jogar em HDR nos jogos compatíveis.

## [0.71.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.70.1...panel-de-control-v0.71.0) (2026-10-15)


### Español

* **Potencia en ARM:** El dial ahora tiene pestañas de CPU y GPU y un candado. Con el candado puesto todo va como antes y las dos suben y bajan juntas. Si lo quitas, puedes bajar la CPU para gastar menos y dejar la GPU arriba en los juegos que tiran de gráfica, o al revés. El dial enseña las dos a la vez, Auto respeta la distancia que dejes entre ellas y el HUD muestra el nivel de la GPU cuando va por su cuenta.
* **Sistema en ARM:** La tarjeta de la GPU ya no dice «Automático» cuando Potencia la está limitando. Ahora enseña la frecuencia máxima real y el nivel que la marca.
* **Pantalla inferior:** En la AYN Thor, el panel de rendimiento de la pantalla de abajo también deja elegir CPU o GPU y unirlas o separarlas.

### English

* **Power on ARM:** The dial now has CPU and GPU tabs and a lock. With the lock on everything works as before and both go up and down together. Turn it off and you can lower the CPU to save power while keeping the GPU high in games that lean on graphics, or the other way round. The dial shows both at once, Auto keeps the gap you set between them and the HUD shows the GPU level when it runs on its own.
* **System on ARM:** The GPU card no longer says "Automatic" while Power is capping it. It now shows the real maximum frequency and the level setting it.
* **Bottom screen:** On the AYN Thor, the performance panel on the bottom screen also lets you pick CPU or GPU and link or split them.

### Italiano

* **Potenza su ARM:** Il selettore ora ha le schede CPU e GPU e un lucchetto. Con il lucchetto chiuso tutto funziona come prima e le due salgono e scendono insieme. Se lo apri, puoi abbassare la CPU per consumare meno e lasciare la GPU alta nei giochi che chiedono grafica, o il contrario. Il selettore mostra entrambe, Auto rispetta la distanza che lasci tra loro e l'HUD mostra il livello della GPU quando va per conto suo.
* **Sistema su ARM:** La scheda della GPU non dice più «Automatico» mentre Potenza la limita. Ora mostra la frequenza massima reale e il livello che la imposta.
* **Schermo inferiore:** Sulla AYN Thor, il pannello delle prestazioni sullo schermo in basso permette anche di scegliere CPU o GPU e di unirle o separarle.

### Deutsch

* **Leistung auf ARM:** Der Regler hat jetzt Tabs für CPU und GPU und ein Schloss. Mit geschlossenem Schloss bleibt alles wie bisher und beide gehen gemeinsam hoch und runter. Öffnest du es, kannst du die CPU senken, um Strom zu sparen, und die GPU in grafiklastigen Spielen oben lassen, oder umgekehrt. Der Regler zeigt beide gleichzeitig, Auto hält den Abstand, den du zwischen ihnen lässt, und das HUD zeigt die GPU-Stufe, wenn sie eigenständig läuft.
* **System auf ARM:** Die GPU-Karte zeigt nicht mehr „Automatisch“, während Leistung sie begrenzt. Jetzt siehst du die echte Höchstfrequenz und die Stufe, die sie festlegt.
* **Unterer Bildschirm:** Auf der AYN Thor kannst du im Leistungsfenster des unteren Bildschirms jetzt auch CPU oder GPU wählen und sie koppeln oder trennen.

### Português (Brasil)

* **Potência no ARM:** O seletor agora tem abas de CPU e GPU e um cadeado. Com o cadeado fechado tudo funciona como antes e as duas sobem e descem juntas. Abrindo, você pode baixar a CPU para gastar menos e deixar a GPU alta nos jogos que puxam gráfico, ou o contrário. O seletor mostra as duas ao mesmo tempo, o Auto respeita a distância que você deixar entre elas e o HUD mostra o nível da GPU quando ela vai por conta própria.
* **Sistema no ARM:** O card da GPU não diz mais "Automático" enquanto a Potência limita ela. Agora mostra a frequência máxima real e o nível que define ela.
* **Tela inferior:** No AYN Thor, o painel de desempenho da tela de baixo também deixa escolher CPU ou GPU e unir ou separar as duas.

## [0.70.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.70.0...panel-de-control-v0.70.1) (2026-10-14)


### Español

* **Pantalla inferior:** En consolas de doble pantalla con Armada, como la AYN Thor, mostrar Panel en la pantalla de abajo vuelve a funcionar. Las últimas versiones de Armada ocupaban esa pantalla por su cuenta y se quedaba en negro. Ahora Panel se la pide a Armada mientras la usas y se la devuelve en cuanto la apagas.

### English

* **Bottom screen:** On dual-screen handhelds with Armada, like the AYN Thor, showing Panel on the bottom screen works again. Recent Armada versions took over that screen on their own and it stayed black. Now Panel borrows it from Armada while you use it and gives it back as soon as you turn it off.

### Italiano

* **Schermo inferiore:** Sulle console a doppio schermo con Armada, come la AYN Thor, mostrare Panel sullo schermo in basso torna a funzionare. Le ultime versioni di Armada occupavano quello schermo per conto loro e restava nero. Ora Panel lo chiede ad Armada mentre lo usi e glielo restituisce appena lo spegni.

### Deutsch

* **Unterer Bildschirm:** Auf Handhelds mit zwei Bildschirmen und Armada, wie der AYN Thor, lässt sich Panel wieder auf dem unteren Bildschirm anzeigen. Neuere Armada-Versionen haben diesen Bildschirm selbst belegt, und er blieb schwarz. Jetzt leiht sich Panel ihn von Armada, solange du ihn nutzt, und gibt ihn zurück, sobald du ihn ausschaltest.

### Português (Brasil)

* **Tela inferior:** Em portáteis de duas telas com Armada, como o AYN Thor, mostrar o Panel na tela de baixo volta a funcionar. As versões mais recentes do Armada ocupavam essa tela por conta própria e ela ficava preta. Agora o Panel pega a tela emprestada do Armada enquanto você usa e devolve assim que você desliga.

## [0.70.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.69.0...panel-de-control-v0.70.0) (2026-10-14)


### Español

* **Modo Descarga:** La pantalla ahora se apaga de verdad en vez de quedarse con poco brillo. Si dejas la consola quieta, una cuenta atrás de 3 segundos te avisa antes, y vuelve al momento en cuanto tocas la pantalla, mueves un joystick o pulsas un botón.
* **Modo Descarga:** La tarjeta está más ordenada y se ve de un vistazo qué cambia: TDP, pantalla y turbo.

### English

* **Download mode:** The screen now really turns off instead of staying dimmed. If you leave the device alone, a 3 second countdown warns you first, and it comes back right away when you touch the screen, move a stick or press a button.
* **Download mode:** The card is tidier and shows at a glance what changes: TDP, screen and turbo.

### Italiano

* **Modalità download:** Ora lo schermo si spegne davvero invece di restare con poca luminosità. Se lasci la console ferma, un conto alla rovescia di 3 secondi ti avvisa prima, e si riaccende subito appena tocchi lo schermo, muovi una levetta o premi un tasto.
* **Modalità download:** La scheda è più ordinata e mostra a colpo d'occhio cosa cambia: TDP, schermo e turbo.

### Deutsch

* **Downloadmodus:** Der Bildschirm geht jetzt wirklich aus, statt nur abgedunkelt zu bleiben. Wenn du das Gerät liegen lässt, warnt dich vorher ein 3-Sekunden-Countdown, und er ist sofort wieder da, sobald du den Bildschirm berührst, einen Stick bewegst oder eine Taste drückst.
* **Downloadmodus:** Die Karte ist aufgeräumter und zeigt auf einen Blick, was sich ändert: TDP, Bildschirm und Turbo.

### Português (Brasil)

* **Modo de download:** Agora a tela desliga de verdade em vez de ficar só com pouco brilho. Se você deixar o aparelho parado, uma contagem de 3 segundos avisa antes, e ela volta na hora quando você toca na tela, mexe um analógico ou aperta um botão.
* **Modo de download:** O card ficou mais organizado e mostra de relance o que muda: TDP, tela e turbo.

## [0.69.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.68.2...panel-de-control-v0.69.0) (2026-10-13)


### Español

* **Equipos:** La AYN Odin 3 con Armada ya se reconoce como tal, con su nombre, su chip Snapdragon 8 Elite y su pantalla OLED, en lugar de aparecer como un equipo ARM cualquiera.
* **Ventiladores:** El ventilador de la Odin 3 ahora aparece y puedes ponerle una curva. Como no tiene sensor de velocidad, se muestra en porcentaje en vez de en RPM.
* **Batería:** En consolas ARM como la Odin 3 o la Thor, Panel ya sabe cuándo están enchufadas. En la Odin 3 el límite de carga funciona de verdad, y al quitarlo vuelve a cargar enseguida.
* **Mandos:** Las palas traseras M1 y M2 de la Odin 3 salen en Mandos y puedes asignarles otro botón. Si la emulación de mando que usas no se las pasa a los juegos, Panel te avisa.
* **Potencia:** En consolas ARM con Armada, volver a poner el ventilador en Automático ya no te cambia el nivel de potencia que habías elegido.
* **Sonido:** Con Armada, el ecualizador se activa a la primera y tarda bastante menos.

### English

* **Devices:** The AYN Odin 3 running Armada is now recognised by name, with its Snapdragon 8 Elite chip and OLED screen, instead of showing up as a generic ARM device.
* **Fans:** The Odin 3 fan now shows up and takes a curve. It has no speed sensor, so it's shown as a percentage instead of RPM.
* **Battery:** On ARM handhelds like the Odin 3 or the Thor, Panel now knows when the charger is plugged in. On the Odin 3 the charge limit really works, and turning it off starts charging again right away.
* **Controllers:** The Odin 3 back buttons M1 and M2 show up in Controllers and can be assigned to another button. If your controller emulation doesn't pass them to games, Panel tells you.
* **Power:** On ARM handhelds with Armada, setting the fan back to Automatic no longer changes the power level you picked.
* **Sound:** With Armada, the equalizer turns on first time and takes a lot less time.

### Italiano

* **Dispositivi:** La AYN Odin 3 con Armada ora viene riconosciuta per nome, con il suo chip Snapdragon 8 Elite e lo schermo OLED, invece di comparire come un dispositivo ARM qualsiasi.
* **Ventole:** La ventola della Odin 3 ora compare e accetta una curva. Non ha un sensore di velocità, quindi si vede in percentuale invece che in RPM.
* **Batteria:** Sulle console ARM come la Odin 3 o la Thor, Panel ora sa quando il caricatore è collegato. Sulla Odin 3 il limite di carica funziona davvero, e togliendolo riprende subito a caricare.
* **Controller:** I tasti posteriori M1 e M2 della Odin 3 compaiono in Controller e si possono assegnare a un altro tasto. Se l'emulazione del controller che usi non li passa ai giochi, Panel te lo dice.
* **Potenza:** Sulle console ARM con Armada, rimettere la ventola in Automatico non cambia più il livello di potenza che avevi scelto.
* **Audio:** Con Armada, l'equalizzatore si attiva al primo colpo e ci mette molto meno.

### Deutsch

* **Geräte:** Die AYN Odin 3 mit Armada wird jetzt mit Namen erkannt, samt Snapdragon 8 Elite und OLED-Bildschirm, statt als beliebiges ARM-Gerät aufzutauchen.
* **Lüfter:** Der Lüfter der Odin 3 wird jetzt angezeigt und lässt sich mit einer Kurve steuern. Er hat keinen Drehzahlsensor, deshalb steht dort ein Prozentwert statt RPM.
* **Akku:** Auf ARM-Handhelds wie der Odin 3 oder der Thor erkennt Panel jetzt, wann das Ladegerät steckt. Auf der Odin 3 funktioniert das Ladelimit wirklich, und wer es ausschaltet, lädt sofort weiter.
* **Controller:** Die hinteren Tasten M1 und M2 der Odin 3 erscheinen unter Controller und lassen sich anders belegen. Wenn deine Controller-Emulation sie nicht an Spiele weitergibt, sagt Panel Bescheid.
* **Leistung:** Auf ARM-Handhelds mit Armada ändert sich die gewählte Leistungsstufe nicht mehr, wenn du den Lüfter wieder auf Automatisch stellst.
* **Ton:** Mit Armada schaltet sich der Equalizer beim ersten Versuch ein und braucht deutlich weniger Zeit.

### Português (Brasil)

* **Aparelhos:** O AYN Odin 3 com Armada agora é reconhecido pelo nome, com o chip Snapdragon 8 Elite e a tela OLED, em vez de aparecer como um aparelho ARM qualquer.
* **Ventoinhas:** A ventoinha do Odin 3 agora aparece e aceita uma curva. Ela não tem sensor de velocidade, então aparece em porcentagem em vez de RPM.
* **Bateria:** Em portáteis ARM como o Odin 3 ou o Thor, o Panel agora sabe quando o carregador está conectado. No Odin 3 o limite de carga funciona de verdade, e ao desligá-lo a carga volta na hora.
* **Controle:** Os botões traseiros M1 e M2 do Odin 3 aparecem em Controle e podem virar outro botão. Se a emulação de controle que você usa não os passa para os jogos, o Panel avisa.
* **Potência:** Em portáteis ARM com Armada, voltar a ventoinha para Automático não muda mais o nível de potência que você escolheu.
* **Som:** Com Armada, o equalizador liga de primeira e demora bem menos.

## [0.68.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.68.1...panel-de-control-v0.68.2) (2026-10-13)


### Español

* **Mando:** Ahora puedes llegar con el mando a todos los botones de Panel, como «Aplicar» en Pantalla, y moverte con izquierda y derecha por filas y listas.
* **Mando:** Al cerrar una ventana, vuelves al botón desde el que la abriste, también con un juego abierto.
* **Mando:** Ya no pierdes la selección al borrar, cancelar o limpiar algo, y las confirmaciones para borrar o instalar empiezan en «Cancelar».
* **Pantalla:** En la vista previa del color, pulsa X para guardar los cambios o Y para deshacerlos.
* **Potencia:** Los avisos de TDP solo aparecen cuando el equipo limita o rechaza el valor que eliges, y ahora se entienden a la primera.

### English

* **Gamepad:** Every button in Panel can now be reached with the gamepad, like Apply in Display, and rows and lists move with left and right.
* **Gamepad:** Closing a window puts the selection back on the button that opened it, also with a game running.
* **Gamepad:** Deleting, cancelling or cleaning something no longer loses the selection. Delete and install confirmations start on Cancel.
* **Display:** In the color preview, X saves the changes and Y undoes them.
* **Power:** TDP notices only show up when the device limits or refuses the value, and they say so in plain words.

### Italiano

* **Controller:** Ora tutti i pulsanti di Panel si raggiungono con il controller, come «Applica» in Schermo, e righe ed elenchi si percorrono con sinistra e destra.
* **Controller:** Chiudendo una finestra, la selezione torna sul pulsante che l'ha aperta, anche con un gioco aperto.
* **Controller:** Eliminando, annullando o pulendo qualcosa, la selezione non sparisce più. Le conferme di eliminazione o installazione partono da Annulla.
* **Schermo:** Nell'anteprima del colore, X salva le modifiche e Y le annulla.
* **Potenza:** Gli avvisi sul TDP compaiono solo quando il dispositivo limita o non accetta il valore, e lo spiegano in modo chiaro.

### Deutsch

* **Controller:** Alle Schaltflächen in Panel sind jetzt mit dem Controller erreichbar, etwa „Anwenden“ unter Bildschirm, und Zeilen und Listen lassen sich mit links und rechts durchgehen.
* **Controller:** Beim Schließen eines Fensters springt die Auswahl zurück auf die Schaltfläche, die es geöffnet hat, auch während ein Spiel läuft.
* **Controller:** Beim Löschen, Abbrechen oder Aufräumen geht die Auswahl nicht mehr verloren. Bestätigungen zum Löschen oder Installieren starten auf Abbrechen.
* **Bildschirm:** In der Farbvorschau speichert X die Änderungen und Y macht sie rückgängig.
* **Leistung:** TDP-Hinweise erscheinen nur noch, wenn das Gerät den Wert begrenzt oder nicht annimmt, und sagen das klar.

### Português (Brasil)

* **Controle:** Agora dá para chegar com o controle a todos os botões do Panel, como «Aplicar» em Tela, e as linhas e listas se percorrem com esquerda e direita.
* **Controle:** Ao fechar uma janela, a seleção volta para o botão que a abriu, também com um jogo aberto.
* **Controle:** Ao apagar, cancelar ou limpar algo, a seleção não some mais. As confirmações de apagar ou instalar começam em Cancelar.
* **Tela:** Na prévia de cor, X salva as alterações e Y desfaz.
* **Potência:** Os avisos de TDP só aparecem quando o aparelho limita ou não aceita o valor, e explicam isso com palavras claras.

## [0.68.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.68.0...panel-de-control-v0.68.1) (2026-10-13)


### Español

* **Cargador:** Si el cargador o el cable fallan y la corriente va y viene, Panel espera a que se estabilice antes de volver a aplicar tus ajustes, en vez de hacerlo en cada corte.
* **Cargador:** Si la corriente se corta varias veces seguidas, Potencia muestra un aviso de fallo en el cargador para que revises el cargador, el cable o el puerto USB-C.

### English

* **Charger:** If the charger or cable fails and power keeps coming and going, Panel waits for it to settle before applying your settings again, instead of doing it on every drop.
* **Charger:** If power drops several times in a row, Power shows a charger fault warning so you can check the charger, the cable or the USB-C port.

### Italiano

* **Caricatore:** Se il caricatore o il cavo hanno problemi e l'alimentazione va e viene, Panel aspetta che si stabilizzi prima di riapplicare le tue impostazioni, invece di farlo a ogni interruzione.
* **Caricatore:** Se l'alimentazione salta più volte di seguito, Potenza mostra un avviso di problema al caricatore, così puoi controllare caricatore, cavo o porta USB-C.

### Deutsch

* **Ladegerät:** Wenn Ladegerät oder Kabel Probleme machen und der Strom kommt und geht, wartet Panel, bis er stabil ist, bevor deine Einstellungen erneut angewendet werden, statt bei jedem Aussetzer.
* **Ladegerät:** Fällt der Strom mehrmals hintereinander aus, zeigt Leistung eine Warnung zu einem Ladegerätfehler an, damit du Ladegerät, Kabel oder USB-C-Anschluss prüfen kannst.

### Português (Brasil)

* **Carregador:** Se o carregador ou o cabo falham e a energia vai e volta, o Panel espera ela se estabilizar antes de aplicar seus ajustes de novo, em vez de fazer isso a cada queda.
* **Carregador:** Se a energia cai várias vezes seguidas, Potência mostra um aviso de falha no carregador para você verificar o carregador, o cabo ou a porta USB-C.

## [0.68.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.67.1...panel-de-control-v0.68.0) (2026-10-13)


### Español

* **Legion Go S:** Panel ya no se queda congelado varios segundos mientras juegas.
* **Legion Go S:** Con la batería baja, el firmware limita el TDP a 15 W hasta reiniciar. Panel ya no se atasca intentando subirlo: aplica lo máximo que se puede y te lo muestra como limitado.
* **Legion Go S:** «Mantener TDP con batería baja» también mantiene tu valor con el cargador puesto, hasta el siguiente reinicio.
* **Limpieza:** Vuelve a funcionar si tienes instalado el plugin Wine Cellar.
* **Batería:** Si pusiste un límite de carga en SteamOS, Panel lo respeta mientras no elijas otro en Panel.
* **Reportes:** Recogen más información para entender por qué la consola no entra en reposo o se despierta sola.

### English

* **Legion Go S:** Panel no longer freezes for a few seconds while you play.
* **Legion Go S:** On low battery the firmware caps the TDP at 15 W until you reboot. Panel no longer gets stuck trying to raise it: it applies the highest value allowed and shows it as limited.
* **Legion Go S:** "Keep TDP on low battery" also keeps your value with the charger plugged in, until the next reboot.
* **Cleanup:** Works again if you have the Wine Cellar plugin installed.
* **Battery:** If you set a charge limit in SteamOS, Panel keeps it until you choose another one in Panel.
* **Reports:** They collect more information to understand why the handheld won't sleep or wakes up on its own.

### Italiano

* **Legion Go S:** Panel non si blocca più per qualche secondo mentre giochi.
* **Legion Go S:** Con la batteria scarica il firmware limita il TDP a 15 W fino al riavvio. Panel non si blocca più cercando di alzarlo: applica il valore più alto consentito e te lo mostra come limitato.
* **Legion Go S:** «Mantieni il TDP con batteria scarica» mantiene il tuo valore anche con il caricatore collegato, fino al riavvio successivo.
* **Pulizia:** Funziona di nuovo se hai installato il plugin Wine Cellar.
* **Batteria:** Se hai impostato un limite di carica in SteamOS, Panel lo rispetta finché non ne scegli un altro in Panel.
* **Segnalazioni:** Raccolgono più informazioni per capire perché la console non va in sospensione o si risveglia da sola.

### Deutsch

* **Legion Go S:** Panel friert beim Spielen nicht mehr für ein paar Sekunden ein.
* **Legion Go S:** Bei niedrigem Akkustand begrenzt die Firmware die TDP bis zum Neustart auf 15 W. Panel bleibt beim Versuch, sie anzuheben, nicht mehr hängen: Es setzt den höchsten erlaubten Wert und zeigt ihn als begrenzt an.
* **Legion Go S:** „TDP bei niedrigem Akkustand halten“ behält deinen Wert auch am Ladegerät bei, bis zum nächsten Neustart.
* **Bereinigung:** Funktioniert wieder, wenn das Plugin Wine Cellar installiert ist.
* **Akku:** Wenn du in SteamOS ein Ladelimit gesetzt hast, behält Panel es bei, bis du in Panel ein anderes wählst.
* **Berichte:** Sie sammeln mehr Informationen, um zu verstehen, warum das Gerät nicht in den Ruhezustand geht oder von selbst aufwacht.

### Português (Brasil)

* **Legion Go S:** O Panel não trava mais por alguns segundos enquanto você joga.
* **Legion Go S:** Com a bateria baixa, o firmware limita o TDP a 15 W até reiniciar. O Panel não fica mais travado tentando aumentá-lo: aplica o valor mais alto permitido e mostra como limitado.
* **Legion Go S:** «Manter o TDP com a bateria baixa» também mantém o seu valor com o carregador conectado, até a próxima reinicialização.
* **Limpeza:** Volta a funcionar se você tiver o plugin Wine Cellar instalado.
* **Bateria:** Se você definiu um limite de carga no SteamOS, o Panel o respeita até você escolher outro no Panel.
* **Relatórios:** Coletam mais informações para entender por que o console não entra em suspensão ou acorda sozinho.

## [0.67.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.67.0...panel-de-control-v0.67.1) (2026-10-09)


### Español

* **General:** Arreglos de cosas menores.

### English

* **General:** Minor fixes.

### Italiano

* **Generale:** Piccole correzioni.

### Deutsch

* **Allgemein:** Kleinere Korrekturen.

### Português (Brasil)

* **Geral:** Pequenas correções.

## [0.67.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.66.0...panel-de-control-v0.67.0) (2026-10-09)


### Español

* **Ajustes:** Mejoras para la depuración y el desarrollo.

### English

* **Settings:** Improvements for debugging and development.

### Italiano

* **Impostazioni:** Miglioramenti per il debug e lo sviluppo.

### Deutsch

* **Einstellungen:** Verbesserungen für Fehlersuche und Entwicklung.

### Português (Brasil)

* **Configurações:** Melhorias para depuração e desenvolvimento.

## [0.66.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.65.0...panel-de-control-v0.66.0) (2026-10-08)


### Español

* **Actualizaciones:** Cuando sale una versión nueva ya no te la pierdes: aparece un aviso abajo en el menú rápido con la versión que tienes y la nueva. «Actualizar» abre las novedades para instalarla y «Más tarde» lo esconde hasta que reinicies Steam.
* **Pantalla:** Al probar un color, el resto del panel ya no se queda en blanco mientras decides si guardar o deshacer.

### English

* **Updates:** You won't miss a new version anymore: a notice shows up at the bottom of the quick access menu with the version you have and the new one. "Update" opens the release notes so you can install it, and "Later" hides it until you restart Steam.
* **Display:** While trying a color, the rest of the panel no longer goes blank as you decide whether to save or undo.

### Italiano

* **Aggiornamenti:** Quando esce una nuova versione non te la perdi più: in fondo al menu di accesso rapido compare un avviso con la versione che hai e quella nuova. «Aggiorna» apre le novità per installarla e «Più tardi» lo nasconde finché non riavvii Steam.
* **Schermo:** Mentre provi un colore, il resto del pannello non diventa più bianco mentre decidi se salvare o annullare.

### Deutsch

* **Updates:** Eine neue Version verpasst du nicht mehr: Unten im Schnellzugriffsmenü erscheint ein Hinweis mit deiner Version und der neuen. „Aktualisieren“ öffnet die Neuerungen zum Installieren, und „Später“ blendet ihn aus, bis du Steam neu startest.
* **Bildschirm:** Wenn du eine Farbe ausprobierst, bleibt der Rest des Panels nicht mehr leer, während du entscheidest, ob du speicherst oder rückgängig machst.

### Português (Brasil)

* **Atualizações:** Você não perde mais uma versão nova: aparece um aviso embaixo no menu de acesso rápido com a versão que você tem e a nova. "Atualizar" abre as novidades para instalar e "Mais tarde" esconde o aviso até você reiniciar o Steam.
* **Tela:** Ao testar uma cor, o resto do painel não fica mais em branco enquanto você decide se salva ou desfaz.

## [0.65.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.64.0...panel-de-control-v0.65.0) (2026-10-08)


### Español

* **Temas:** Si un tema se ve raro o algo no encaja, ahora tienes «¿Problemas con un tema?» al final de Temas. Revisa lo que suele romperlos: otros temas o perfiles de CSS Loader activos a la vez, restos que CSS Loader sigue cargando aunque no salgan en su lista, estilos que se quedan pegados en Steam, varios temas Hooandee encendidos a la vez y ajustes de pantalla fuera de lo normal, como la escala, la resolución o Steam beta. Con «Solucionar problemas» se queda activo solo el tema Hooandee que elijas, los restos se apartan sin borrar nada y todo se puede deshacer desde ahí.
* **Temas:** Si otro tema deja el menú rápido en negro y no puedes llegar a Panel, ahora sale un aviso que abre esa misma ayuda.
* **Temas:** La ficha de cada tema ocupa menos: el botón para activarlo, desactivarlo o instalarlo está arriba a la derecha y la descripción va debajo a lo ancho.

### English

* **Themes:** If a theme looks off or something doesn't fit, you now have "Trouble with a theme?" at the bottom of Themes. It checks what usually breaks them: other CSS Loader themes or profiles active at the same time, leftovers CSS Loader still loads even though they're not in its list, styles that get stuck in Steam, several Hooandee themes on at once and display settings that aren't the default, like scale, resolution or Steam beta. "Fix problems" keeps only the Hooandee theme you pick, sets the leftovers aside without deleting anything, and it can all be undone from there.
* **Themes:** If another theme turns the quick access menu black and you can't reach Panel, a notification now shows up that opens that same check.
* **Themes:** Each theme's page takes less space: the button to turn it on, turn it off or install it sits at the top right and the description runs full width underneath.

### Italiano

* **Temi:** Se un tema si vede strano o qualcosa non torna, ora hai «Problemi con un tema?» in fondo a Temi. Controlla quello che di solito li rompe: altri temi o profili di CSS Loader attivi insieme, residui che CSS Loader continua a caricare anche se non compaiono nella sua lista, stili che restano appiccicati in Steam, più temi Hooandee accesi insieme e impostazioni dello schermo fuori dal normale, come la scala, la risoluzione o Steam beta. Con «Risolvi i problemi» resta attivo solo il tema Hooandee che scegli, i residui vengono messi da parte senza cancellare nulla e si può annullare tutto da lì.
* **Temi:** Se un altro tema rende nero il menu di accesso rapido e non riesci ad arrivare a Panel, ora compare un avviso che apre questo stesso controllo.
* **Temi:** La scheda di ogni tema occupa meno spazio: il pulsante per attivarlo, disattivarlo o installarlo è in alto a destra e la descrizione va sotto, a tutta larghezza.

### Deutsch

* **Themes:** Wenn ein Theme seltsam aussieht oder etwas nicht passt, findest du jetzt ganz unten unter Themes „Probleme mit einem Theme?“. Es prüft, was sie meistens kaputt macht: andere Themes oder Profile von CSS Loader, die gleichzeitig aktiv sind, Reste, die CSS Loader weiter lädt, obwohl sie nicht in seiner Liste stehen, Stile, die in Steam hängen bleiben, mehrere Hooandee-Themes gleichzeitig und Anzeigeeinstellungen abseits vom Standard wie Skalierung, Auflösung oder die Steam-Beta. Mit „Probleme beheben“ bleibt nur das Hooandee-Theme aktiv, das du auswählst, Reste werden beiseitegelegt, ohne etwas zu löschen, und alles lässt sich dort wieder rückgängig machen.
* **Themes:** Wenn ein anderes Theme das Schnellzugriffsmenü schwarz macht und du Panel nicht mehr erreichst, erscheint jetzt eine Benachrichtigung, die genau diese Prüfung öffnet.
* **Themes:** Die Seite jedes Themes braucht weniger Platz: Der Knopf zum Aktivieren, Deaktivieren oder Installieren sitzt oben rechts, und die Beschreibung läuft darunter über die ganze Breite.

### Português (Brasil)

* **Temas:** Se um tema estiver estranho ou algo não encaixar, agora tem "Problemas com um tema?" no final de Temas. Ele verifica o que costuma quebrá-los: outros temas ou perfis do CSS Loader ativos ao mesmo tempo, restos que o CSS Loader continua carregando mesmo sem aparecer na lista dele, estilos que ficam presos no Steam, vários temas Hooandee ligados ao mesmo tempo e configurações de tela fora do normal, como a escala, a resolução ou o Steam beta. Com "Resolver problemas" fica ativo só o tema Hooandee que você escolher, os restos são separados sem apagar nada e dá para desfazer tudo por ali.
* **Temas:** Se outro tema deixar o menu de acesso rápido preto e você não conseguir chegar ao Panel, agora aparece um aviso que abre essa mesma verificação.
* **Temas:** A página de cada tema ocupa menos espaço: o botão para ativar, desativar ou instalar fica no canto superior direito e a descrição vai embaixo, na largura toda.

## [0.64.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.63.0...panel-de-control-v0.64.0) (2026-10-08)


### Español

* **Temas:** Los ajustes de un tema pueden tener ahora un apartado «Extra» al final, con opciones que se salen de su diseño original. Eclipse lo estrena: ahí puedes quitar la oscuridad del fondo de Inicio y ver la imagen de la ficha del juego entera, sin el eclipse.

### English

* **Themes:** A theme's settings can now have an "Extra" section at the end, with options that step outside its original design. Eclipse is the first to use it: there you can drop the Home background darkness and see the game page image in full, without the eclipse.

### Italiano

* **Temi:** Le impostazioni di un tema ora possono avere una sezione «Extra» in fondo, con opzioni che escono dal suo design originale. Eclipse è il primo a usarla: lì puoi togliere l'oscuramento dello sfondo della Home e vedere l'immagine della scheda del gioco per intero, senza l'eclissi.

### Deutsch

* **Themes:** Die Einstellungen eines Themes können jetzt am Ende einen Bereich „Extra“ haben, mit Optionen, die vom ursprünglichen Design abweichen. Eclipse nutzt ihn als Erstes: Dort kannst du die Abdunklung des Startseiten-Hintergrunds abschalten und das Bild der Spielseite vollständig sehen, ohne Verfinsterung.

### Português (Brasil)

* **Temas:** Os ajustes de um tema agora podem ter uma seção "Extra" no final, com opções que fogem do design original. O Eclipse é o primeiro a usar: lá dá para tirar o escurecimento do fundo do Início e ver a imagem da página do jogo inteira, sem o eclipse.

## [0.63.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.62.0...panel-de-control-v0.63.0) (2026-10-07)


### Español

* **Temas:** Llega Eclipse, un tema nuevo inspirado en el espacio y los eclipses. En el Inicio tus juegos son planetas sobre el horizonte, con un satélite que orbita el que tienes seleccionado, y al pulsar A se abre un menú rápido alrededor del juego para jugar, ver detalles, ajustes o el mando. Todo va sobre negro puro, con estrellas y un brillo suave solo en lo que miras, así que en pantallas OLED luce especialmente bien. No se queda en el Inicio: cambia todo Steam, y Panel y Colores también se adaptan a él. Puedes elegir entre nueve colores de planeta y ajustar las estrellas y las animaciones a tu gusto. Lo tienes en Temas.
* **Personalizar:** El color de acento tiene una opción nueva, «Por defecto», que viene marcada de serie. Con ella Panel se pone el color del tema que tengas, y con Eclipse cambia al momento cuando eliges otro planeta. Si eliges un color concreto, ese manda.
* **Temas:** Las descripciones de los temas ya se leen en alemán y en portugués en vez de salir en inglés.

### English

* **Themes:** Meet Eclipse, a new theme inspired by space and eclipses. On Home your games are planets over the horizon, with a satellite orbiting the one you have selected, and pressing A opens a quick menu around the game to play, see details, settings or the controller. Everything sits on pure black, with stars and a soft glow only on what you're looking at, so it looks especially good on OLED screens. It doesn't stop at Home: it changes all of Steam, and Panel and Colores dress up to match. You can pick from nine planet colours and tune the stars and animations to your liking. You'll find it in Themes.
* **Customize:** The accent colour has a new "Default" option, selected out of the box. With it Panel takes the colour of the theme you have on, and with Eclipse it changes instantly when you pick another planet. If you choose a specific colour, that one wins.
* **Themes:** Theme descriptions now read in German and Portuguese instead of falling back to English.

### Italiano

* **Temi:** Arriva Eclipse, un nuovo tema ispirato allo spazio e alle eclissi. Nella Home i tuoi giochi sono pianeti sull'orizzonte, con un satellite che orbita intorno a quello selezionato, e premendo A si apre un menu rapido attorno al gioco per giocare, vedere i dettagli, le impostazioni o il controller. Tutto è su nero puro, con le stelle e un bagliore leggero solo su ciò che guardi, quindi sugli schermi OLED rende particolarmente bene. Non si ferma alla Home: cambia tutto Steam, e anche Panel e Colores si adattano a lui. Puoi scegliere tra nove colori di pianeta e regolare stelle e animazioni come preferisci. Lo trovi in Temi.
* **Personalizza:** Il colore d'accento ha una nuova opzione, «Predefinito», selezionata di serie. Con questa Panel prende il colore del tema che hai attivo, e con Eclipse cambia all'istante quando scegli un altro pianeta. Se scegli un colore preciso, vale quello.
* **Temi:** Le descrizioni dei temi ora si leggono in tedesco e in portoghese invece di comparire in inglese.

### Deutsch

* **Themes:** Neu ist Eclipse, ein Theme, inspiriert vom Weltall und von Sonnenfinsternissen. Auf dem Startbildschirm sind deine Spiele Planeten über dem Horizont, ein Satellit umkreist den ausgewählten, und mit A öffnet sich rund um das Spiel ein Schnellmenü zum Spielen, für Details, Einstellungen oder den Controller. Alles liegt auf reinem Schwarz, mit Sternen und einem sanften Leuchten nur dort, wo du hinschaust, deshalb sieht es auf OLED-Bildschirmen besonders gut aus. Es bleibt nicht beim Startbildschirm: Es verändert ganz Steam, und auch Panel und Colores passen sich an. Du kannst zwischen neun Planetenfarben wählen und Sterne und Animationen nach deinem Geschmack einstellen. Du findest es unter Themes.
* **Anpassen:** Die Akzentfarbe hat eine neue Option „Standard“, die von Anfang an ausgewählt ist. Damit übernimmt Panel die Farbe deines Themes, und mit Eclipse wechselt sie sofort, wenn du einen anderen Planeten wählst. Wählst du eine bestimmte Farbe, gilt diese.
* **Themes:** Die Theme-Beschreibungen sind jetzt auf Deutsch und Portugiesisch statt auf Englisch.

### Português (Brasil)

* **Temas:** Chegou o Eclipse, um tema novo inspirado no espaço e nos eclipses. No Início seus jogos são planetas sobre o horizonte, com um satélite orbitando o que está selecionado, e ao apertar A abre um menu rápido em volta do jogo para jogar, ver detalhes, ajustes ou o controle. Tudo fica sobre preto puro, com estrelas e um brilho suave só no que você está olhando, então em telas OLED ele fica especialmente bonito. Ele não fica só no Início: muda o Steam inteiro, e o Panel e o Colores também combinam com ele. Dá para escolher entre nove cores de planeta e ajustar as estrelas e as animações do seu jeito. Ele está em Temas.
* **Personalizar:** A cor de destaque ganhou uma opção nova, "Padrão", que já vem marcada. Com ela o Panel usa a cor do tema que você está usando, e com o Eclipse muda na hora quando você escolhe outro planeta. Se você escolher uma cor específica, vale ela.
* **Temas:** As descrições dos temas agora aparecem em alemão e português em vez de inglês.

## [0.62.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.61.1...panel-de-control-v0.62.0) (2026-10-05)


### Español

* **ARM:** Panel ya funciona en consolas ARM. La AYN Thor se reconoce por su nombre y cualquier otra ARM aparece con su modelo y su chip reales, no como un PC genérico. Como el Snapdragon no tiene límite en vatios, la potencia va por niveles del 1 al 10 que limitan a la vez la CPU y la GPU, y debajo ves las frecuencias reales de cada nivel. Los presets, los perfiles por juego, el modo Descarga y el Auto-TDP también funcionan con niveles.
* **ARM:** La ventana de frecuencia de la CPU, los núcleos activos y el reloj de la GPU funcionan en el Snapdragon. Las curvas de ventilador le quitan el ventilador a Armada mientras las usas y se lo devuelven en Auto, la batería enseña el consumo y la autonomía de verdad, y el color, el modo nocturno, el HUD, el ecualizador y las opciones de lanzamiento con Proton ARM64 también funcionan. Lo que el hardware no permite, como el límite de carga de la Thor, se oculta en vez de fingir que funciona.
* **AYN Thor:** Panel puede ocupar la pantalla de abajo en modo juego: un panel táctil con rendimiento, objetivo de FPS, ventilador, brillo de las dos pantallas, volumen, luces, Turbo, captura, teclado y acceso al menú rápido, con los FPS reales del juego arriba. Se dibuja directamente sobre esa pantalla, así que el juego de arriba no pierde fotogramas. Se activa en Ajustes.
* **Opciones de lanzamiento:** Ahora también se encuentran las versiones de Proton instaladas por el sistema, como el proton-cachyos de CachyOS, y se muestran sus opciones de verdad.

### English

* **ARM:** Panel now works on ARM handhelds. The AYN Thor is recognised by name and any other ARM device shows up with its real model and chip instead of as a generic PC. Snapdragon has no watt limit, so power works in levels from 1 to 10 that cap the CPU and GPU together, with the real frequencies of each level shown underneath. Presets, per-game profiles, Download mode and Auto-TDP work with levels too.
* **ARM:** The CPU frequency window, active cores and GPU clock work on Snapdragon. Fan curves take the fan from Armada while you use them and hand it back in Auto, the battery shows real power draw and time left, and colour, night mode, the HUD, the equalizer and launch options with ARM64 Proton work as well. Anything the hardware doesn't allow, like the Thor's charge limit, is hidden instead of pretending to work.
* **AYN Thor:** Panel can take over the bottom screen in game mode: a touch deck with performance, FPS target, fan, brightness for both screens, volume, lights, Turbo, screenshot, keyboard and the quick access menu, with the game's real frame rate on top. It's drawn straight onto that screen, so the game on top doesn't lose frames. Turn it on in Settings.
* **Launch options:** Proton builds installed system-wide, like CachyOS's proton-cachyos, are now found too, and their real options are shown.

### Italiano

* **ARM:** Panel ora funziona sulle console ARM. La AYN Thor viene riconosciuta per nome e qualsiasi altra ARM appare con il suo modello e il suo chip reali, non come un PC generico. Lo Snapdragon non ha un limite in watt, quindi la potenza funziona a livelli da 1 a 10 che limitano insieme CPU e GPU, con le frequenze reali di ogni livello mostrate sotto. Anche i preset, i profili per gioco, la modalità Download e l'Auto-TDP funzionano a livelli.
* **ARM:** La finestra di frequenza della CPU, i core attivi e il clock della GPU funzionano sullo Snapdragon. Le curve della ventola prendono la ventola da Armada mentre le usi e gliela restituiscono in Auto, la batteria mostra il consumo e l'autonomia reali, e anche il colore, la modalità notte, l'HUD, l'equalizzatore e le opzioni di avvio con Proton ARM64 funzionano. Quello che l'hardware non permette, come il limite di carica della Thor, viene nascosto invece di fingere che funzioni.
* **AYN Thor:** Panel può occupare lo schermo inferiore in modalità gioco: un pannello touch con prestazioni, obiettivo FPS, ventola, luminosità di entrambi gli schermi, volume, luci, Turbo, screenshot, tastiera e accesso al menu rapido, con gli FPS reali del gioco in alto. Viene disegnato direttamente su quello schermo, così il gioco sopra non perde fotogrammi. Si attiva nelle Impostazioni.
* **Opzioni di avvio:** Ora vengono trovate anche le versioni di Proton installate dal sistema, come proton-cachyos di CachyOS, e se ne mostrano le opzioni reali.

### Deutsch

* **ARM:** Panel funktioniert jetzt auf ARM-Handhelds. Die AYN Thor wird mit Namen erkannt, und jedes andere ARM-Gerät erscheint mit seinem echten Modell und Chip statt als generischer PC. Snapdragon hat kein Watt-Limit, deshalb läuft die Leistung über Stufen von 1 bis 10, die CPU und GPU gemeinsam begrenzen, und darunter stehen die echten Frequenzen jeder Stufe. Presets, Profile pro Spiel, der Download-Modus und Auto-TDP funktionieren ebenfalls mit Stufen.
* **ARM:** Das CPU-Frequenzfenster, die aktiven Kerne und der GPU-Takt funktionieren auf Snapdragon. Lüfterkurven übernehmen den Lüfter von Armada, solange du sie nutzt, und geben ihn in Auto zurück. Der Akku zeigt den echten Verbrauch und die Restlaufzeit, und auch Farbe, Nachtmodus, HUD, Equalizer und Startoptionen mit ARM64-Proton funktionieren. Was die Hardware nicht erlaubt, etwa das Ladelimit der Thor, wird ausgeblendet, statt so zu tun, als würde es funktionieren.
* **AYN Thor:** Panel kann im Spielmodus den unteren Bildschirm übernehmen: ein Touch-Panel mit Leistung, FPS-Ziel, Lüfter, Helligkeit beider Bildschirme, Lautstärke, Beleuchtung, Turbo, Screenshot, Tastatur und Schnellzugriffsmenü, oben mit den echten FPS des Spiels. Es wird direkt auf diesen Bildschirm gezeichnet, sodass das Spiel oben keine Bilder verliert. Einschalten in den Einstellungen.
* **Startoptionen:** Systemweit installierte Proton-Versionen wie proton-cachyos von CachyOS werden jetzt ebenfalls gefunden, und ihre echten Optionen werden angezeigt.

### Português (Brasil)

* **ARM:** O Panel agora funciona em portáteis ARM. O AYN Thor é reconhecido pelo nome e qualquer outro ARM aparece com o modelo e o chip reais, não como um PC genérico. Como o Snapdragon não tem limite em watts, a potência funciona em níveis de 1 a 10 que limitam a CPU e a GPU ao mesmo tempo, com as frequências reais de cada nível logo abaixo. Os presets, os perfis por jogo, o modo Download e o Auto-TDP também funcionam com níveis.
* **ARM:** A janela de frequência da CPU, os núcleos ativos e o clock da GPU funcionam no Snapdragon. As curvas de ventoinha pegam a ventoinha do Armada enquanto você usa e devolvem no Auto, a bateria mostra o consumo e a autonomia de verdade, e a cor, o modo noturno, o HUD, o equalizador e as opções de inicialização com Proton ARM64 também funcionam. O que o hardware não permite, como o limite de carga do Thor, fica escondido em vez de fingir que funciona.
* **AYN Thor:** O Panel pode ocupar a tela de baixo no modo de jogo: um painel touch com desempenho, meta de FPS, ventoinha, brilho das duas telas, volume, luzes, Turbo, captura de tela, teclado e acesso ao menu rápido, com o FPS real do jogo no topo. Ele é desenhado direto nessa tela, então o jogo de cima não perde quadros. Ative em Ajustes.
* **Opções de inicialização:** Agora as versões do Proton instaladas pelo sistema, como o proton-cachyos do CachyOS, também são encontradas, e as opções reais delas aparecem.

## [0.61.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.61.0...panel-de-control-v0.61.1) (2026-10-02)


### Español

* **Panel:** Si tenías la escala de la interfaz de Steam más pequeña de lo normal, Panel podía enseñar los iconos un instante y quedarse en blanco. Ahora se abre bien con cualquier escala, y además ya no parpadea al abrirlo.

### English

* **Panel:** If you had Steam's interface scale set smaller than default, Panel could flash its icons for a moment and then go blank. It now opens properly at any scale, and it no longer flickers when you open it.

### Italiano

* **Panel:** Se avevi la scala dell'interfaccia di Steam più piccola del normale, Panel poteva mostrare le icone per un attimo e poi restare vuoto. Ora si apre correttamente con qualsiasi scala e non sfarfalla più quando lo apri.

### Deutsch

* **Panel:** Wenn die Oberflächenskalierung von Steam kleiner als normal eingestellt war, konnte Panel kurz seine Symbole zeigen und dann leer bleiben. Jetzt öffnet es sich bei jeder Skalierung richtig und flackert beim Öffnen nicht mehr.

### Português (Brasil)

* **Panel:** Se a escala da interface do Steam estava menor que o normal, o Panel podia mostrar os ícones por um instante e depois ficar em branco. Agora ele abre direitinho em qualquer escala e não pisca mais ao abrir.

## [0.61.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.60.0...panel-de-control-v0.61.0) (2026-10-02)


### Español

* **TDP:** Con el cargador, el TDP manual ya puede pasar del máximo que da el fabricante: hasta 40 W en las consolas AMD y hasta 120 W en las Strix Halo (con su refrigeración externa si la necesitan). También puedes bajar hasta 3 W. Esa parte se marca en morado o en azul claro: Panel pide el valor, pero es el firmware el que decide si lo acepta, y el dial enseña siempre lo que se está aplicando de verdad. Los presets y el Auto-TDP siguen dentro del rango seguro.
* **TDP:** La Zotac Zone vuelve a tener control de TDP en SteamOS.
* **TDP:** Si le quitas el TDP a Handheld Daemon desde Panel, por ejemplo en la MSI Claw A8, ya no tienes que volver a hacerlo después de cada reinicio.
* **Auto-TDP:** El TDP inicial ya no se mueve solo al cambiar el mínimo o el máximo.

### English

* **TDP:** On the charger, manual TDP can now go past the manufacturer's maximum: up to 40 W on AMD handhelds and up to 120 W on Strix Halo (with its external cooling if it needs it). You can also go down to 3 W. That part is marked in purple or light blue: Panel asks for the value, but the firmware decides whether to accept it, and the dial always shows what is really being applied. Presets and Auto-TDP stay inside the safe range.
* **TDP:** The Zotac Zone has TDP control again on SteamOS.
* **TDP:** If you take TDP over from Handheld Daemon in Panel, for example on the MSI Claw A8, you no longer have to do it again after every restart.
* **Auto-TDP:** The initial TDP no longer moves on its own when you change the minimum or maximum.

### Italiano

* **TDP:** Con il caricatore, il TDP manuale ora può superare il massimo indicato dal produttore: fino a 40 W sulle console AMD e fino a 120 W sulle Strix Halo (con il loro raffreddamento esterno, se serve). Puoi anche scendere fino a 3 W. Quella parte è segnata in viola o in azzurro: Panel richiede il valore, ma è il firmware a decidere se accettarlo, e il quadrante mostra sempre ciò che viene applicato davvero. I preset e l'Auto-TDP restano nell'intervallo sicuro.
* **TDP:** La Zotac Zone ha di nuovo il controllo del TDP su SteamOS.
* **TDP:** Se togli il TDP a Handheld Daemon da Panel, per esempio sulla MSI Claw A8, non devi più rifarlo dopo ogni riavvio.
* **Auto-TDP:** Il TDP iniziale non si sposta più da solo quando cambi il minimo o il massimo.

### Deutsch

* **TDP:** Am Ladegerät kann der manuelle TDP jetzt über das Maximum des Herstellers hinausgehen: bis 40 W auf AMD-Handhelds und bis 120 W auf Strix Halo (mit externer Kühlung, falls nötig). Nach unten geht es bis 3 W. Dieser Bereich ist lila oder hellblau markiert: Panel fordert den Wert an, aber die Firmware entscheidet, ob sie ihn annimmt, und die Anzeige zeigt immer, was wirklich angewendet wird. Presets und Auto-TDP bleiben im sicheren Bereich.
* **TDP:** Die Zotac Zone hat unter SteamOS wieder TDP-Steuerung.
* **TDP:** Wenn du Handheld Daemon in Panel den TDP abnimmst, zum Beispiel auf der MSI Claw A8, musst du das nicht mehr nach jedem Neustart wiederholen.
* **Auto-TDP:** Der Start-TDP verschiebt sich nicht mehr von selbst, wenn du Minimum oder Maximum änderst.

### Português (Brasil)

* **TDP:** No carregador, o TDP manual agora pode passar do máximo que o fabricante indica: até 40 W nos portáteis AMD e até 120 W nos Strix Halo (com a refrigeração externa, se precisarem). Também dá para descer até 3 W. Essa parte fica marcada em roxo ou azul-claro: o Panel pede o valor, mas é o firmware que decide se aceita, e o mostrador sempre mostra o que está sendo aplicado de verdade. Os presets e o Auto-TDP continuam dentro da faixa segura.
* **TDP:** O Zotac Zone voltou a ter controle de TDP no SteamOS.
* **TDP:** Se você tirar o TDP do Handheld Daemon pelo Panel, por exemplo no MSI Claw A8, não precisa mais fazer isso de novo a cada reinício.
* **Auto-TDP:** O TDP inicial não se mexe mais sozinho quando você muda o mínimo ou o máximo.

## [0.60.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.59.0...panel-de-control-v0.60.0) (2026-10-01)


### Español

* **TDP:** La OneXFly Apex ya puede pasar de los 54 W: llega a 55 W con batería y a 80 W con el cargador, que es lo que da OneXPlayer de fábrica. Si tienes la refrigeración líquida Frost Bay, activa "Cooler externo puesto" en Ajustes y con el cargador puedes subir hasta 120 W.
* **TDP:** En la Apex y en la X2 Mini Pro, con el cooler externo activado, en algunos sistemas el TDP se quedaba en 80 W aunque pidieras más. Ahora llega de verdad a lo que marcas.
* **Reportes:** Los reportes de problemas incluyen qué tienes conectado (docks, mandos, memorias USB, gráficas externas...), sin números de serie ni nombres personales, para entender mejor los fallos que dependen de un accesorio.

### English

* **TDP:** The OneXFly Apex can now go past 54 W: up to 55 W on battery and 80 W on the charger, which is what OneXPlayer rates it at. If you have the Frost Bay liquid cooler, turn on "External cooler attached" in Settings and you can go up to 120 W on the charger.
* **TDP:** On the Apex and the X2 Mini Pro, with the external cooler turned on, some systems kept the TDP at 80 W even when you asked for more. It now really reaches what you set.
* **Reports:** Problem reports include what you have plugged in (docks, controllers, USB drives, external GPUs...), without serial numbers or personal names, to better understand issues that depend on an accessory.

### Italiano

* **TDP:** La OneXFly Apex ora può superare i 54 W: arriva a 55 W a batteria e a 80 W con il caricatore, cioè quello che OneXPlayer dichiara di fabbrica. Se hai il raffreddamento a liquido Frost Bay, attiva "Sistema di raffreddamento esterno collegato" nelle Impostazioni e con il caricatore puoi salire fino a 120 W.
* **TDP:** Sulla Apex e sulla X2 Mini Pro, con il raffreddamento esterno attivato, su alcuni sistemi il TDP restava a 80 W anche se chiedevi di più. Ora arriva davvero al valore che imposti.
* **Segnalazioni:** Le segnalazioni di problemi includono cosa hai collegato (dock, controller, chiavette USB, schede grafiche esterne...), senza numeri di serie né nomi personali, per capire meglio i problemi legati a un accessorio.

### Deutsch

* **TDP:** Der OneXFly Apex kann jetzt über 54 W hinaus: bis zu 55 W im Akkubetrieb und 80 W am Ladegerät, so wie OneXPlayer ihn ab Werk angibt. Wenn du die Frost-Bay-Wasserkühlung hast, schalte in den Einstellungen "Externe Kühlung angeschlossen" ein, dann geht es am Ladegerät bis 120 W.
* **TDP:** Beim Apex und beim X2 Mini Pro blieb der TDP mit eingeschalteter externer Kühlung auf manchen Systemen bei 80 W, auch wenn du mehr eingestellt hast. Jetzt kommt wirklich an, was du einstellst.
* **Berichte:** Problemberichte enthalten, was angeschlossen ist (Docks, Controller, USB-Sticks, externe Grafikkarten...), ohne Seriennummern oder persönliche Namen, damit sich Fehler, die an einem Zubehör hängen, besser verstehen lassen.

### Português (Brasil)

* **TDP:** O OneXFly Apex agora pode passar dos 54 W: chega a 55 W na bateria e a 80 W no carregador, que é o que a OneXPlayer indica de fábrica. Se você tem o resfriamento líquido Frost Bay, ative "Cooler externo conectado" nas Configurações e no carregador dá para subir até 120 W.
* **TDP:** No Apex e no X2 Mini Pro, com o cooler externo ativado, em alguns sistemas o TDP ficava em 80 W mesmo pedindo mais. Agora chega de verdade ao valor que você define.
* **Relatórios:** Os relatórios de problemas incluem o que está conectado (docks, controles, pendrives, placas de vídeo externas...), sem números de série nem nomes pessoais, para entender melhor os problemas que dependem de um acessório.

## [0.59.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.58.3...panel-de-control-v0.59.0) (2026-10-01)


### Español

* **Reportes:** Los reportes de problemas son ahora mucho más listos. Panel guarda su propio historial de la última semana, se da cuenta si otro plugin o programa está tocando el TDP o los ventiladores y apunta lo que cambia en cada sección, así puedo entender y arreglar los fallos mucho más rápido.
* **Arranque:** En algunas consolas, como la ROG Ally o la MSI Claw, Panel ya no se queda unos segundos bloqueado al arrancar.

### English

* **Reports:** Problem reports are now much smarter. Panel keeps its own history of the last week, notices when another plugin or program is touching the TDP or the fans, and notes what changes in each section, so I can understand and fix issues much faster.
* **Startup:** On some handhelds, like the ROG Ally or the MSI Claw, Panel no longer freezes for a few seconds when it starts.

### Italiano

* **Segnalazioni:** Le segnalazioni di problemi ora sono molto più intelligenti. Panel tiene un proprio storico dell'ultima settimana, si accorge se un altro plugin o programma sta toccando il TDP o le ventole e annota cosa cambia in ogni sezione, così posso capire e risolvere i problemi molto più in fretta.
* **Avvio:** Su alcune console, come la ROG Ally o la MSI Claw, Panel non si blocca più per qualche secondo all'avvio.

### Deutsch

* **Berichte:** Problemberichte sind jetzt viel klüger. Panel führt einen eigenen Verlauf der letzten Woche, merkt, wenn ein anderes Plugin oder Programm am TDP oder an den Lüftern dreht, und notiert, was sich in jedem Bereich ändert. So kann ich Fehler viel schneller verstehen und beheben.
* **Start:** Auf manchen Handhelds, etwa dem ROG Ally oder der MSI Claw, hängt Panel beim Start nicht mehr ein paar Sekunden fest.

### Português (Brasil)

* **Relatórios:** Os relatórios de problemas agora são muito mais inteligentes. O Panel guarda seu próprio histórico da última semana, percebe quando outro plugin ou programa está mexendo no TDP ou nas ventoinhas e anota o que muda em cada seção, assim consigo entender e corrigir os problemas muito mais rápido.
* **Inicialização:** Em alguns portáteis, como o ROG Ally ou o MSI Claw, o Panel não trava mais por alguns segundos ao iniciar.

## [0.58.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.58.2...panel-de-control-v0.58.3) (2026-09-30)


### Español

* **Temas:** Si combinas mis temas, por ejemplo Gallery con un tema de teclado o con Luminous Atlas, ahora todos se ven completos y no solo a medias.
* **Reportes:** Los reportes de problemas incluyen cuáles de mis temas tienes, para entender mejor los fallos visuales.

### English

* **Themes:** If you combine my themes, for example Gallery with a keyboard theme or with Luminous Atlas, they now all show in full instead of only halfway.
* **Reports:** Problem reports include which of my themes you have, to better understand visual issues.

### Italiano

* **Temi:** Se combini i miei temi, per esempio Gallery con un tema della tastiera o con Luminous Atlas, ora si vedono tutti per intero e non più solo a metà.
* **Segnalazioni:** Le segnalazioni di problemi includono quali dei miei temi hai, per capire meglio i problemi visivi.

### Deutsch

* **Themes:** Wenn du meine Themes kombinierst, zum Beispiel Gallery mit einem Tastatur-Theme oder mit Luminous Atlas, werden jetzt alle vollständig angezeigt statt nur halb.
* **Berichte:** Problemberichte enthalten, welche meiner Themes du hast, um optische Fehler besser zu verstehen.

### Português (Brasil)

* **Temas:** Se você combinar meus temas, por exemplo Gallery com um tema de teclado ou com Luminous Atlas, agora todos aparecem por completo, e não só pela metade.
* **Relatórios:** Os relatórios de problemas incluem quais dos meus temas você tem, para entender melhor os problemas visuais.

## [0.58.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.58.1...panel-de-control-v0.58.2) (2026-09-30)


### Español

* **TDP:** En la Legion Go S, los TDP bajos ahora se respetan de verdad en los juegos, sin que los menús pierdan fluidez. Y si el equipo no puede bajar tanto como pides, la sección de Potencia te lo avisa.
* **Reportes:** Los reportes de problemas traen algo más de información para entender los reinicios inesperados.

### English

* **TDP:** On the Legion Go S, low TDP values are now really respected in games, and the menus stay smooth. If the device can't go as low as you ask, the Power section lets you know.
* **Reports:** Problem reports include a bit more information to help understand unexpected restarts.

### Italiano

* **TDP:** Sulla Legion Go S, i TDP bassi ora vengono rispettati davvero nei giochi, senza che i menu perdano fluidità. E se il dispositivo non può scendere quanto chiedi, la sezione Potenza te lo segnala.
* **Segnalazioni:** Le segnalazioni di problemi includono qualche informazione in più per capire i riavvii inattesi.

### Deutsch

* **TDP:** Auf der Legion Go S werden niedrige TDP-Werte in Spielen jetzt wirklich eingehalten, und die Menüs bleiben flüssig. Kann das Gerät nicht so weit heruntergehen wie gewünscht, weist der Bereich Leistung darauf hin.
* **Berichte:** Problemberichte enthalten etwas mehr Informationen, um unerwartete Neustarts besser zu verstehen.

### Português (Brasil)

* **TDP:** No Legion Go S, TDPs baixos agora são respeitados de verdade nos jogos, sem os menus perderem fluidez. E se o aparelho não puder baixar tanto quanto você pede, a seção Potência avisa.
* **Relatórios:** Os relatórios de problemas trazem um pouco mais de informação para entender reinícios inesperados.

## [0.58.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.58.0...panel-de-control-v0.58.1) (2026-09-29)


### Español

* **TDP:** En ASUS y Lenovo, Panel de Control mantiene mejor el TDP que elijas, también al cambiar el perfil de rendimiento o al enchufar el cargador.

### English

* **TDP:** On ASUS and Lenovo, Panel de Control holds the TDP you pick more reliably, including when the performance profile changes or the charger is plugged in.

### Italiano

* **TDP:** Su ASUS e Lenovo, Panel de Control mantiene meglio il TDP che scegli, anche quando cambia il profilo di prestazioni o colleghi il caricatore.

### Deutsch

* **TDP:** Auf ASUS und Lenovo hält Panel de Control die gewählte TDP zuverlässiger, auch wenn sich das Leistungsprofil ändert oder das Netzteil eingesteckt wird.

### Português (Brasil)

* **TDP:** Em ASUS e Lenovo, o Panel de Control mantém melhor o TDP que você escolher, inclusive ao mudar o perfil de desempenho ou ligar o carregador.

## [0.58.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.57.4...panel-de-control-v0.58.0) (2026-09-29)


### Español

* **Dispositivos:** La OneXPlayer X2 Mini Pro y la OneXPlayer 3 ya se reconocen por su nombre en vez de salir como equipo genérico. La X2 Mini Pro llega a 55 W con batería y a 80 W con el cargador, y a 120 W si conectas la refrigeración líquida externa y lo activas en Ajustes. La OneXPlayer 3 llega a 35 W, y a 45 W experimentales con el cargador si los desbloqueas a mano.
* **Sobremesa:** Los PC de sobremesa ya no salen como equipo genérico. Puedes ajustar la potencia de la CPU Intel y de la gráfica AMD sin pasar nunca de lo que marca su firmware, y los ventiladores de la placa siguen la curva. Si tu sistema no carga el driver de esos ventiladores, en Ventiladores hay un interruptor para activarlo.
* **Ventiladores:** Se ha intentado arreglar que en algunos PC de sobremesa con gráfica AMD el ventilador de la gráfica no subiera y la gráfica se calentara de más. Ese ventilador ya no lo toca Panel, lo lleva la propia gráfica.
* **TDP:** Cuando el equipo no deja leer el límite de TDP que se está aplicando, el aviso ahora explica qué se ha enviado y cómo comprobarlo.
* **Reportes:** Los reportes de problemas traen más datos de los PC de sobremesa y de la OneXPlayer 3.

### English

* **Devices:** The OneXPlayer X2 Mini Pro and the OneXPlayer 3 are now recognised by name instead of showing up as a generic device. The X2 Mini Pro goes up to 55 W on battery and 80 W on the charger, and up to 120 W if you attach the external liquid cooler and turn it on in Settings. The OneXPlayer 3 goes up to 35 W, and to an experimental 45 W on the charger if you unlock it by hand.
* **Desktop:** Desktop PCs no longer show up as a generic device. You can adjust Intel CPU and AMD graphics power without ever going past what their firmware allows, and the motherboard fans follow the curve. If your system doesn't load the driver for those fans, the Fans tab has a switch to turn it on.
* **Fans:** An attempt has been made to fix the graphics fan not speeding up on some desktop PCs with AMD graphics, which let the card run too hot. Panel no longer touches that fan; the graphics card handles it itself.
* **TDP:** When the device can't read back the TDP limit being applied, the message now explains what was sent and how to check it.
* **Reports:** Problem reports include more details from desktop PCs and the OneXPlayer 3.

### Italiano

* **Dispositivi:** OneXPlayer X2 Mini Pro e OneXPlayer 3 ora vengono riconosciute per nome invece di comparire come dispositivo generico. La X2 Mini Pro arriva a 55 W a batteria e a 80 W con il caricatore, e fino a 120 W se colleghi il raffreddamento a liquido esterno e lo attivi nelle Impostazioni. La OneXPlayer 3 arriva a 35 W, e a 45 W sperimentali con il caricatore se li sblocchi a mano.
* **Desktop:** I PC desktop non compaiono più come dispositivo generico. Puoi regolare la potenza della CPU Intel e della grafica AMD senza mai superare quanto consente il loro firmware, e le ventole della scheda madre seguono la curva. Se il tuo sistema non carica il driver di quelle ventole, nella scheda Ventole c'è un interruttore per attivarlo.
* **Ventole:** Si è cercato di risolvere il problema per cui su alcuni PC desktop con grafica AMD la ventola della scheda video non aumentava e la grafica si scaldava troppo. Panel non tocca più quella ventola, la gestisce la scheda video stessa.
* **TDP:** Quando il dispositivo non permette di rileggere il limite di TDP applicato, l'avviso ora spiega cosa è stato inviato e come verificarlo.
* **Segnalazioni:** Le segnalazioni di problemi includono più dati dai PC desktop e dalla OneXPlayer 3.

### Deutsch

* **Geräte:** Die OneXPlayer X2 Mini Pro und die OneXPlayer 3 werden jetzt mit Namen erkannt, statt als generisches Gerät zu erscheinen. Die X2 Mini Pro schafft 55 W im Akkubetrieb und 80 W am Netzteil, und bis zu 120 W, wenn du die externe Wasserkühlung anschließt und sie in den Einstellungen aktivierst. Die OneXPlayer 3 schafft 35 W, und experimentelle 45 W am Netzteil, wenn du sie von Hand freischaltest.
* **Desktop:** Desktop-PCs erscheinen nicht mehr als generisches Gerät. Du kannst die Leistung der Intel-CPU und der AMD-Grafik anpassen, ohne je über das hinauszugehen, was ihre Firmware erlaubt, und die Mainboard-Lüfter folgen der Kurve. Wenn dein System den Treiber für diese Lüfter nicht lädt, gibt es unter Lüfter einen Schalter dafür.
* **Lüfter:** Es wurde versucht zu beheben, dass auf manchen Desktop-PCs mit AMD-Grafik der Grafiklüfter nicht hochdrehte und die Karte zu heiß wurde. Panel steuert diesen Lüfter nicht mehr, das übernimmt die Grafikkarte selbst.
* **TDP:** Wenn das Gerät das angewendete TDP-Limit nicht zurücklesen kann, erklärt der Hinweis jetzt, was gesendet wurde und wie man es prüft.
* **Berichte:** Problemberichte enthalten mehr Daten von Desktop-PCs und der OneXPlayer 3.

### Português (Brasil)

* **Dispositivos:** O OneXPlayer X2 Mini Pro e o OneXPlayer 3 agora são reconhecidos pelo nome em vez de aparecerem como dispositivo genérico. O X2 Mini Pro chega a 55 W na bateria e a 80 W no carregador, e até 120 W se você conectar o resfriamento líquido externo e ativar nos Ajustes. O OneXPlayer 3 chega a 35 W, e a 45 W experimentais no carregador se você desbloquear manualmente.
* **Desktop:** Os PCs de mesa não aparecem mais como dispositivo genérico. Dá para ajustar a potência da CPU Intel e da placa de vídeo AMD sem nunca passar do que o firmware delas permite, e as ventoinhas da placa-mãe seguem a curva. Se o seu sistema não carrega o driver dessas ventoinhas, na aba Ventoinhas tem um botão para ativá-lo.
* **Ventoinhas:** Foi feita uma tentativa de corrigir a ventoinha da placa de vídeo não acelerar em alguns PCs de mesa com placa AMD, o que deixava a placa esquentar demais. O Panel não mexe mais nessa ventoinha, quem cuida dela é a própria placa de vídeo.
* **TDP:** Quando o dispositivo não permite ler de volta o limite de TDP aplicado, o aviso agora explica o que foi enviado e como conferir.
* **Relatórios:** Os relatórios de problemas trazem mais dados dos PCs de mesa e do OneXPlayer 3.

## [0.57.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.57.3...panel-de-control-v0.57.4) (2026-09-28)


### Español

* **TDP:** Se ha intentado arreglar que en la Legion Go 2 el TDP dejara de aplicarse o se quedara como no disponible, sobre todo en CachyOS, aunque también podía pasar en SteamOS y Bazzite. Si el firmware no responde, la consola pasa a su modo equilibrado y vuelve al TDP elegido en cuanto el firmware lo acepta.
* **Reportes:** Los reportes de problemas explican mejor qué pasa con el TDP, también al bajar del 20 % de batería.

### English

* **TDP:** An attempt has been made to fix the TDP on the Legion Go 2 no longer applying or staying unavailable, mostly on CachyOS, although it could also happen on SteamOS and Bazzite. If the firmware does not respond, the handheld switches to its balanced mode and goes back to the selected TDP as soon as the firmware accepts it.
* **Reports:** Problem reports explain better what happens with the TDP, including when the battery drops below 20 %.

### Italiano

* **TDP:** Si è cercato di risolvere il problema per cui sulla Legion Go 2 il TDP smetteva di essere applicato o restava non disponibile, soprattutto su CachyOS, anche se poteva succedere anche su SteamOS e Bazzite. Se il firmware non risponde, la console passa alla sua modalità bilanciata e torna al TDP scelto appena il firmware lo accetta.
* **Segnalazioni:** Le segnalazioni di problemi spiegano meglio cosa succede con il TDP, anche quando la batteria scende sotto il 20 %.

### Deutsch

* **TDP:** Es wurde versucht zu beheben, dass die TDP auf der Legion Go 2 nicht mehr angewendet wurde oder nicht verfügbar blieb, vor allem unter CachyOS, auch wenn es unter SteamOS und Bazzite ebenfalls vorkommen konnte. Reagiert die Firmware nicht, wechselt das Gerät in ihren ausgewogenen Modus und kehrt zur gewählten TDP zurück, sobald die Firmware sie annimmt.
* **Berichte:** Problemberichte zeigen besser, was mit der TDP passiert, auch wenn der Akku unter 20 % fällt.

### Português (Brasil)

* **TDP:** Foi feita uma tentativa de corrigir o TDP no Legion Go 2 deixar de ser aplicado ou ficar indisponível, principalmente no CachyOS, embora também pudesse acontecer no SteamOS e no Bazzite. Se o firmware não responder, o console passa para o modo equilibrado dele e volta ao TDP escolhido assim que o firmware o aceitar.
* **Relatórios:** Os relatórios de problemas explicam melhor o que acontece com o TDP, inclusive quando a bateria fica abaixo de 20 %.

## [0.57.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.57.2...panel-de-control-v0.57.3) (2026-09-28)


### Español

* **Limpieza:** Se ha intentado arreglar que Limpieza no dejara limpiar nada, y ya no muestra avisos innecesarios.
* **Ecualizador:** Se ha intentado arreglar que el TDP bajara con el ecualizador activo en la Steam Deck OLED con overclock.
* **Reportes:** Los reportes de problemas son más completos.

### English

* **Cleanup:** An attempt has been made to fix Cleanup not letting you clean anything, and it no longer shows unnecessary warnings.
* **Equalizer:** An attempt has been made to fix the TDP dropping with the equalizer on for an overclocked Steam Deck OLED.
* **Reports:** Problem reports are more complete.

### Italiano

* **Pulizia:** Si è cercato di risolvere il problema per cui Pulizia non permetteva di pulire nulla, e non mostra più avvisi inutili.
* **Equalizzatore:** Si è cercato di risolvere il calo del TDP con l'equalizzatore attivo su Steam Deck OLED in overclock.
* **Segnalazioni:** Le segnalazioni di problemi sono più complete.

### Deutsch

* **Bereinigung:** Es wurde versucht zu beheben, dass sich mit der Bereinigung nichts bereinigen ließ, und sie zeigt keine unnötigen Warnungen mehr.
* **Equalizer:** Es wurde versucht zu beheben, dass die TDP bei einem übertakteten Steam Deck OLED mit aktivem Equalizer abfiel.
* **Berichte:** Problemberichte sind vollständiger.

### Português (Brasil)

* **Limpeza:** Foi feita uma tentativa de corrigir a Limpeza não deixar limpar nada, e ela não mostra mais avisos desnecessários.
* **Equalizador:** Foi feita uma tentativa de corrigir a queda do TDP com o equalizador ativo no Steam Deck OLED com overclock.
* **Relatórios:** Os relatórios de problemas estão mais completos.

## [0.57.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.57.1...panel-de-control-v0.57.2) (2026-09-28)


### Español

* **Reportes:** Los reportes de problemas indican ahora qué versión de Steam usas, estable o beta. Así se ve enseguida si un fallo en otro plugin, como SteamGridDB o ProtonDB Badges, viene de la beta de Steam y no de Panel.

### English

* **Reports:** Problem reports now say which Steam version you're on, stable or beta. That makes it clear right away when a problem in another plugin, like SteamGridDB or ProtonDB Badges, comes from the Steam beta and not from Panel.

### Italiano

* **Segnalazioni:** Le segnalazioni di problemi ora indicano quale versione di Steam usi, stabile o beta. Così si capisce subito se un problema in un altro plugin, come SteamGridDB o ProtonDB Badges, dipende dalla beta di Steam e non da Panel.

### Deutsch

* **Berichte:** Problemberichte zeigen jetzt, welche Steam-Version du nutzt, stabil oder Beta. So ist sofort klar, ob ein Fehler in einem anderen Plugin wie SteamGridDB oder ProtonDB Badges von der Steam-Beta kommt und nicht von Panel.

### Português (Brasil)

* **Relatórios:** Os relatórios de problemas agora mostram qual versão do Steam você usa, estável ou beta. Assim dá para ver na hora se um erro em outro plugin, como SteamGridDB ou ProtonDB Badges, vem da beta do Steam e não do Panel.

## [0.57.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.57.0...panel-de-control-v0.57.1) (2026-09-28)


### Español

* **Temas:** Instalar, actualizar o aplicar un tema ya no falla con «La operación no ha terminado de forma segura». Pasaba cuando había algún tema de la comunidad dañado en la carpeta de temas, y a partir de ahí no se podía hacer nada con ningún tema. Si algo falla, ahora se muestra un código que ayuda a encontrar el motivo, y un tema de Panel dañado se arregla volviendo a instalarlo, conservando tus ajustes.
* **Temas:** Hooandee y Luminous Atlas se pueden mezclar sin que se pisen. Al activar uno, las secciones que comparten pasan al que acabas de activar, y para repartirlas basta con activar la sección que quieras en cada tema. Así se evitan las portadas descuadradas y recortadas que salían con los dos temas a la vez, y al desactivar un tema el otro recupera sus secciones.
* **Temas:** Con Hooandee y las noticias de Inicio ocultas, bajar desde el carrusel ya no deja la pantalla vacía.
* **Menú rápido:** «Amigos y chat» vuelve a abrir tus amigos aunque hayas ocultado esa pestaña del menú rápido, en lugar de mostrar otra pestaña a pantalla completa.
* **Limpieza:** Una biblioteca de Steam en una tarjeta o disco que no está conectado aparece con el nombre de la unidad y como «Unidad no conectada», en lugar de «run» y un error de lectura.

### English

* **Themes:** Installing, updating or applying a theme no longer fails with "The operation didn't complete". It happened when a damaged community theme was sitting in the themes folder, and from then on no theme could be changed. If something does fail, a code is now shown to help find the cause, and a damaged Panel theme can be fixed by reinstalling it, keeping your settings.
* **Themes:** Hooandee and Luminous Atlas can be mixed without overlapping. Turning one on moves the sections they share to the theme you just turned on, and to split them you only need to turn on the section you want in each theme. This avoids the misaligned, cropped covers that showed up with both themes at once, and turning a theme off gives its sections back to the other one.
* **Themes:** With Hooandee and the Home news hidden, moving down from the carousel no longer leaves the screen empty.
* **Quick Access:** "Friends & Chat" opens your friends again even if you hid that tab from Quick Access, instead of showing another tab full screen.
* **Cleanup:** A Steam library on a card or drive that isn't connected shows the drive's name and "Drive not connected", instead of "run" and a read error.

### Italiano

* **Temi:** Installare, aggiornare o applicare un tema non fallisce più con «L'operazione non è stata completata». Succedeva quando nella cartella dei temi c'era un tema della community danneggiato, e da quel momento non si poteva più cambiare nessun tema. Se qualcosa non va, ora compare un codice che aiuta a trovarne il motivo, e un tema di Panel danneggiato si ripara reinstallandolo, mantenendo le tue impostazioni.
* **Temi:** Hooandee e Luminous Atlas si possono combinare senza sovrapporsi. Attivandone uno, le sezioni che condividono passano al tema appena attivato, e per dividerle basta attivare la sezione che vuoi in ciascun tema. Così spariscono le copertine storte e tagliate che apparivano con entrambi i temi attivi, e disattivando un tema l'altro recupera le sue sezioni.
* **Temi:** Con Hooandee e le notizie della Home nascoste, scendere dal carosello non lascia più lo schermo vuoto.
* **Menu rapido:** «Amici e chat» torna ad aprire i tuoi amici anche se hai nascosto quella scheda dal menu rapido, invece di mostrare un'altra scheda a schermo intero.
* **Pulizia:** Una libreria di Steam su una scheda o un disco non collegato mostra il nome dell'unità e «Unità non collegata», invece di «run» e di un errore di lettura.

### Deutsch

* **Themes:** Ein Theme zu installieren, zu aktualisieren oder anzuwenden schlägt nicht mehr mit „Der Vorgang wurde nicht abgeschlossen“ fehl. Das passierte, wenn ein beschädigtes Community-Theme im Theme-Ordner lag, und danach ließ sich kein Theme mehr ändern. Falls doch etwas schiefgeht, wird jetzt ein Code angezeigt, der bei der Ursache hilft, und ein beschädigtes Panel-Theme lässt sich durch eine Neuinstallation reparieren, ohne deine Einstellungen zu verlieren.
* **Themes:** Hooandee und Luminous Atlas lassen sich kombinieren, ohne sich zu überlagern. Wenn du eines aktivierst, übernimmt es die gemeinsamen Bereiche, und zum Aufteilen reicht es, in jedem Theme den gewünschten Bereich zu aktivieren. So verschwinden die verschobenen, abgeschnittenen Cover, die mit beiden Themes gleichzeitig auftraten, und beim Deaktivieren eines Themes bekommt das andere seine Bereiche zurück.
* **Themes:** Mit Hooandee und ausgeblendeten News auf der Startseite bleibt der Bildschirm nicht mehr leer, wenn du vom Karussell nach unten gehst.
* **Schnellzugriff:** „Freunde & Chat“ öffnet wieder deine Freunde, auch wenn du diesen Tab im Schnellzugriff ausgeblendet hast, statt einen anderen Tab im Vollbild zu zeigen.
* **Bereinigung:** Eine Steam-Bibliothek auf einer Karte oder einem Laufwerk, das nicht verbunden ist, erscheint mit dem Namen des Laufwerks und „Laufwerk nicht verbunden“ statt mit „run“ und einem Lesefehler.

### Português (Brasil)

* **Temas:** Instalar, atualizar ou aplicar um tema não falha mais com «A operação não foi concluída». Acontecia quando havia um tema da comunidade danificado na pasta de temas, e a partir daí não dava para mudar nenhum tema. Se algo der errado, agora aparece um código que ajuda a achar o motivo, e um tema do Panel danificado se conserta reinstalando, mantendo suas configurações.
* **Temas:** Hooandee e Luminous Atlas podem ser combinados sem se sobrepor. Ao ativar um, as seções que eles compartilham passam para o tema que você acabou de ativar, e para dividi-las basta ativar a seção que quiser em cada tema. Isso evita as capas desalinhadas e cortadas que apareciam com os dois temas ao mesmo tempo, e ao desativar um tema o outro recupera suas seções.
* **Temas:** Com o Hooandee e as notícias do Início ocultas, descer a partir do carrossel não deixa mais a tela vazia.
* **Acesso rápido:** «Amigos e chat» volta a abrir seus amigos mesmo que você tenha ocultado essa aba do acesso rápido, em vez de mostrar outra aba em tela cheia.
* **Limpeza:** Uma biblioteca do Steam em um cartão ou disco que não está conectado aparece com o nome da unidade e «Unidade não conectada», em vez de «run» e um erro de leitura.

## [0.57.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.56.1...panel-de-control-v0.57.0) (2026-09-27)


### Español

* **Temas:** La sección Temas se divide en dos pestañas, Sistema y Teclados. En Sistema siguen los temas de siempre, y Teclados enseña lo que viene: temas para el teclado en pantalla de Steam, con diseño propio, efectos al pulsar y sonido.
* **Ambiente:** Nueva sección con un adelanto de lo que llega pronto: fondos propios en Inicio, música, radio y vídeos en un mini reproductor flotante que sigue sonando mientras juegas.

### English

* **Themes:** The Themes section is split into two tabs, System and Keyboards. System keeps the themes you already know, and Keyboards gives a first look at what's coming: themes for Steam's on-screen keyboard, with their own look, press effects and sound.
* **Ambient:** A new section with a sneak peek of what's on the way: custom Home backgrounds, music, radio and videos in a floating mini player that keeps playing while you game.

### Italiano

* **Temi:** La sezione Temi ora ha due schede, Sistema e Tastiere. In Sistema trovi i temi di sempre, mentre Tastiere mostra cosa sta per arrivare: temi per la tastiera su schermo di Steam, con aspetto proprio, effetti alla pressione e suoni.
* **Atmosfera:** Una nuova sezione con un'anteprima di ciò che arriverà presto: sfondi personalizzati per la Home, musica, radio e video in un mini lettore fluttuante che continua a suonare mentre giochi.

### Deutsch

* **Themes:** Der Bereich Themes hat jetzt zwei Tabs, System und Tastaturen. Unter System findest du die gewohnten Themes, und Tastaturen zeigt, was als Nächstes kommt: Themes für die Bildschirmtastatur von Steam, mit eigenem Look, Effekten beim Drücken und Sound.
* **Ambiente:** Ein neuer Bereich mit einem Vorgeschmack auf das, was bald kommt: eigene Hintergründe für die Startseite, Musik, Radio und Videos in einem schwebenden Mini-Player, der auch beim Spielen weiterläuft.

### Português (Brasil)

* **Temas:** A seção Temas agora tem duas abas, Sistema e Teclados. Em Sistema ficam os temas de sempre, e Teclados mostra o que vem por aí: temas para o teclado na tela do Steam, com visual próprio, efeitos ao tocar e som.
* **Ambiente:** Nova seção com uma prévia do que chega em breve: fundos personalizados no Início, música, rádio e vídeos em um mini player flutuante que continua tocando enquanto você joga.

## [0.56.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.56.0...panel-de-control-v0.56.1) (2026-09-26)


### Español

* **Temas:** Aplicar un tema ya no falla con el aviso «La recuperación de temas está bloqueada». Pasaba cuando había instalado algún tema de la comunidad con muchas opciones o con un formato poco habitual, y bloqueaba todos los temas aunque no se hubiera cambiado nada. Recargar Panel a mitad de un cambio tampoco deja los temas bloqueados hasta reiniciar.

### English

* **Themes:** Applying a theme no longer fails with the "Theme recovery is blocked" warning. It happened when a community theme with lots of options or an unusual format was installed, and it locked every theme even though nothing had changed. Reloading Panel in the middle of a change no longer leaves themes locked until a reboot either.

### Italiano

* **Temi:** Applicare un tema non fallisce più con l'avviso «Il ripristino dei temi è bloccato». Succedeva quando era installato un tema della community con molte opzioni o con un formato poco comune, e bloccava tutti i temi anche se non era cambiato nulla. Anche ricaricare Panel a metà di una modifica non lascia più i temi bloccati fino al riavvio.

### Deutsch

* **Themes:** Ein Theme anzuwenden schlägt nicht mehr mit der Meldung „Die Theme-Wiederherstellung ist blockiert“ fehl. Das passierte, wenn ein Community-Theme mit vielen Optionen oder einem ungewöhnlichen Format installiert war, und blockierte alle Themes, obwohl sich nichts geändert hatte. Auch wenn Panel mitten in einer Änderung neu geladen wird, bleiben die Themes nicht mehr bis zum Neustart gesperrt.

### Português (Brasil)

* **Temas:** Aplicar um tema não falha mais com o aviso «A recuperação de temas está bloqueada». Acontecia quando havia algum tema da comunidade instalado com muitas opções ou com um formato pouco comum, e bloqueava todos os temas mesmo sem nada ter mudado. Recarregar o Panel no meio de uma mudança também não deixa mais os temas bloqueados até reiniciar.

## [0.56.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.55.1...panel-de-control-v0.56.0) (2026-09-25)


### Español

* **Temas:** Llega Luminous Atlas, un tema con una estética muy distinta a la de Steam, elementos dinámicos, menú de acceso rápido para cada juego y un montón de opciones para personalizarlo a tu gusto. Lo encontrarás en la sección Temas.

### English

* **Themes:** Luminous Atlas arrives, a theme that looks nothing like stock Steam, with dynamic elements, a quick access menu for every game and plenty of options to make it your own. You will find it in the Themes section.

### Italiano

* **Temi:** Arriva Luminous Atlas, un tema con un'estetica molto diversa da quella di Steam, elementi dinamici, un menu di accesso rapido per ogni gioco e tantissime opzioni per personalizzarlo a tuo gusto. Lo trovi nella sezione Temi.

### Deutsch

* **Themes:** Luminous Atlas ist da, ein Theme mit einem ganz anderen Look als Steam, dynamischen Elementen, einem Schnellzugriffsmenü für jedes Spiel und jeder Menge Optionen, um es nach deinem Geschmack anzupassen. Du findest es im Bereich Themes.

### Português (Brasil)

* **Temas:** Chegou o Luminous Atlas, um tema com um visual bem diferente do Steam, elementos dinâmicos, menu de acesso rápido para cada jogo e um monte de opções para personalizar do seu jeito. Você o encontra na seção Temas.

## [0.55.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.55.0...panel-de-control-v0.55.1) (2026-09-24)


### Español

* **Auto-TDP:** Vuelve a estar disponible en las consolas que controlan la potencia con RyzenAdj, como la AOKZOE A1X, las GPD Win 5 y Win Max 2 o la OneXFly F1 Pro, y en las ROG y Legion que no exponen los controles del firmware. Desde la versión 0.54 había desaparecido de estos equipos.

### English

* **Auto-TDP:** It is available again on handhelds that control power through RyzenAdj, such as the AOKZOE A1X, the GPD Win 5 and Win Max 2 or the OneXFly F1 Pro, and on ROG and Legion devices that do not expose the firmware controls. It had disappeared from these devices since version 0.54.

### Italiano

* **Auto-TDP:** È di nuovo disponibile sulle console che gestiscono la potenza con RyzenAdj, come AOKZOE A1X, GPD Win 5 e Win Max 2 o OneXFly F1 Pro, e sui dispositivi ROG e Legion che non espongono i controlli del firmware. Dalla versione 0.54 era sparito da questi dispositivi.

### Deutsch

* **Auto-TDP:** Ist wieder verfügbar auf Handhelds, die die Leistung über RyzenAdj steuern, etwa AOKZOE A1X, GPD Win 5 und Win Max 2 oder OneXFly F1 Pro, sowie auf ROG- und Legion-Geräten, die die Firmware-Steuerung nicht bereitstellen. Seit Version 0.54 fehlte es auf diesen Geräten.

### Português (Brasil)

* **Auto-TDP:** Voltou a estar disponível nos portáteis que controlam a potência com RyzenAdj, como o AOKZOE A1X, os GPD Win 5 e Win Max 2 ou o OneXFly F1 Pro, e nos ROG e Legion que não expõem os controles do firmware. Desde a versão 0.54 ele tinha sumido desses aparelhos.

## [0.55.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.54.4...panel-de-control-v0.55.0) (2026-09-23)

### Español

* **Potencia en Steam Deck:** En el modo Personalizado del impulso, SlowPPT y FastPPT pueden subir hasta 29 y 30 W. Si tu Deck no tiene overclock, verás un aviso al pasar de 15 W, porque para aprovecharlo hace falta una BIOS modificada. El TDP, los presets y el Auto-TDP siguen limitados al máximo de tu Deck.
* **Temas:** Si la instalación o la activación de un tema se interrumpe, los temas ya no se quedan bloqueados en la comprobación. Panel de Control aparta lo que quedó a medias y puedes volver a instalar o cambiar de tema. Si no puede recuperar el estado anterior de los temas, mantiene el actual y te lo indica.

### English

* **Power on Steam Deck:** In the custom boost mode, SlowPPT and FastPPT can now go up to 29 and 30 W. If your Deck is not overclocked, a notice appears above 15 W, since a modified BIOS is needed to make use of it. TDP, presets and Auto-TDP stay capped at your Deck's maximum.
* **Themes:** If a theme install or activation is interrupted, themes no longer stay blocked on the check. Panel de Control sets aside what was left half done and you can install or switch themes again. If it cannot restore the previous theme state, it keeps the current one and lets you know.

### Italiano

* **Potenza su Steam Deck:** Nella modalità personalizzata del boost, SlowPPT e FastPPT possono ora arrivare a 29 e 30 W. Se la tua Deck non è in overclock, sopra i 15 W compare un avviso, perché per sfruttarlo serve un BIOS modificato. TDP, preset e Auto-TDP restano limitati al massimo della tua Deck.
* **Temi:** Se l'installazione o l'attivazione di un tema si interrompe, i temi non restano più bloccati nella verifica. Panel de Control mette da parte ciò che è rimasto a metà e puoi di nuovo installare o cambiare tema. Se non riesce a ripristinare lo stato precedente dei temi, mantiene quello attuale e te lo segnala.

### Deutsch

* **Leistung auf dem Steam Deck:** Im benutzerdefinierten Boost-Modus können SlowPPT und FastPPT jetzt bis 29 und 30 W gehen. Ist dein Deck nicht übertaktet, erscheint über 15 W ein Hinweis, denn dafür ist ein modifiziertes BIOS nötig. TDP, Voreinstellungen und Auto-TDP bleiben auf das Maximum deines Decks begrenzt.
* **Themes:** Wird die Installation oder Aktivierung eines Themes unterbrochen, bleiben Themes nicht mehr bei der Prüfung blockiert. Panel de Control legt das Halbfertige beiseite, und du kannst wieder Themes installieren oder wechseln. Lässt sich der vorherige Theme-Zustand nicht wiederherstellen, bleibt der aktuelle erhalten und du wirst darauf hingewiesen.

### Português (Brasil)

* **Potência no Steam Deck:** No modo personalizado do boost, SlowPPT e FastPPT agora podem chegar a 29 e 30 W. Se o seu Deck não tiver overclock, aparece um aviso acima de 15 W, porque é preciso uma BIOS modificada para aproveitar. TDP, predefinições e Auto-TDP continuam limitados ao máximo do seu Deck.
* **Temas:** Se a instalação ou a ativação de um tema for interrompida, os temas não ficam mais travados na verificação. O Painel de Controle deixa de lado o que ficou pela metade e você pode instalar ou trocar de tema de novo. Se não conseguir restaurar o estado anterior dos temas, mantém o atual e avisa você.

## [0.54.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.54.3...panel-de-control-v0.54.4) (2026-09-23)


### Español

* **Potencia en Legion Go S:** Si el firmware deja de aplicar el TDP que eliges y se queda en otro valor, Panel de Control intenta recuperarlo reactivando el modo personalizado. Si no lo consigue, el control de potencia sigue disponible y lo vuelve a intentar más tarde, en lugar de repetir lo mismo sin parar.
* **Limpieza de Steam:** Un archivo de juego de Steam dañado ya no impide comprobar toda la biblioteca. Solo ese juego queda protegido y el resto de datos se puede limpiar con normalidad.
* **Reportes:** Los reportes explican mejor los problemas de TDP: indican si otro servicio del sistema está cambiando la potencia y el motivo exacto cuando el firmware rechaza un valor.

### English

* **Power on Legion Go S:** If the firmware stops applying the TDP you choose and sticks to another value, Panel de Control now tries to recover it by re-enabling the custom mode. If that does not work, power control stays available and tries again later instead of repeating the same attempt endlessly.
* **Steam Cleanup:** A damaged Steam game file no longer prevents checking the whole library. Only that game stays protected and the rest of the data can be cleaned as usual.
* **Reports:** Reports now explain TDP problems better: they show whether another system service is changing the power limits and the exact reason when the firmware rejects a value.

### Italiano

* **Potenza su Legion Go S:** Se il firmware smette di applicare il TDP scelto e resta su un altro valore, Panel de Control prova a recuperarlo riattivando la modalità personalizzata. Se non ci riesce, il controllo della potenza resta disponibile e riprova più tardi, invece di ripetere lo stesso tentativo senza fine.
* **Pulizia di Steam:** Un file di gioco di Steam danneggiato non impedisce più di controllare l'intera libreria. Solo quel gioco resta protetto e il resto dei dati si può pulire normalmente.
* **Segnalazioni:** Le segnalazioni spiegano meglio i problemi di TDP: indicano se un altro servizio di sistema sta modificando la potenza e il motivo esatto quando il firmware rifiuta un valore.

### Deutsch

* **Leistung auf Legion Go S:** Wenn die Firmware die gewählte TDP nicht mehr übernimmt und bei einem anderen Wert bleibt, versucht Panel de Control jetzt, sie durch erneutes Aktivieren des benutzerdefinierten Modus wiederherzustellen. Klappt das nicht, bleibt die Leistungssteuerung verfügbar und versucht es später erneut, statt denselben Versuch endlos zu wiederholen.
* **Steam-Bereinigung:** Eine beschädigte Steam-Spieldatei verhindert nicht mehr die Prüfung der ganzen Bibliothek. Nur dieses Spiel bleibt geschützt, die übrigen Daten lassen sich wie gewohnt bereinigen.
* **Berichte:** Berichte erklären TDP-Probleme jetzt besser: Sie zeigen, ob ein anderer Systemdienst die Leistungsgrenzen ändert, und den genauen Grund, wenn die Firmware einen Wert ablehnt.

### Português (Brasil)

* **Potência no Legion Go S:** Se o firmware deixar de aplicar o TDP escolhido e ficar preso em outro valor, o Painel de Controle agora tenta recuperá-lo reativando o modo personalizado. Se não conseguir, o controle de potência continua disponível e tenta de novo mais tarde, em vez de repetir a mesma tentativa sem parar.
* **Limpeza do Steam:** Um arquivo de jogo do Steam danificado não impede mais a verificação de toda a biblioteca. Só esse jogo fica protegido e o restante dos dados pode ser limpo normalmente.
* **Relatórios:** Os relatórios explicam melhor os problemas de TDP: mostram se outro serviço do sistema está alterando a potência e o motivo exato quando o firmware rejeita um valor.

## [0.54.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.54.2...panel-de-control-v0.54.3) (2026-09-22)


### Español

* **Potencia en Lenovo Legion:** Al conectar el cargador, el control manual de TDP ya no se queda limitado por un valor incorrecto del firmware. Puedes elegir el máximo seguro de tu equipo; si la alimentación o el firmware no lo admite en ese momento, el ajuste se conserva y Panel de Control te avisa sin intentar aplicarlo continuamente.
* **Limpieza de Steam:** Si una biblioteca o unidad de Steam no está disponible, todavía puedes limpiar los datos comprobados de los juegos instalados en las demás unidades. Los datos cuya identidad no es segura continúan protegidos.
* **Auriculares Bluetooth:** Con el ecualizador activado, el sonido cambia automáticamente a los auriculares cuando los conectas y conserva los volúmenes correctos al desconectarlos o volver a conectarlos.
* **Nombre del plugin:** La lista de Decky muestra directamente el nombre de Panel de Control en el idioma elegido, sin enseñar brevemente el nombre en español antes de traducirlo.

### English

* **Power on Lenovo Legion:** On supported devices, manual TDP while plugged in is no longer capped by an incorrect firmware value. You can select the device's safe maximum; if power delivery or firmware cannot accept it at that moment, your setting stays selected and Panel de Control explains the limitation without continuously retrying.
* **Steam Cleanup:** If one Steam library or drive is unavailable, you can still clean verified data for installed games on the other drives. Anything that cannot be identified safely remains protected.
* **Bluetooth headphones:** With the equalizer enabled, audio now switches automatically when you connect Bluetooth headphones and keeps the correct volumes when they disconnect or reconnect.
* **Plugin name:** Decky's plugin list now shows the localized Panel de Control name immediately, without briefly displaying the Spanish name first.

### Italiano

* **Potenza su Lenovo Legion:** Sui dispositivi compatibili, il TDP manuale con l'alimentatore collegato non viene più limitato da un valore errato del firmware. Puoi scegliere il massimo sicuro del dispositivo; se l'alimentazione o il firmware non lo accetta in quel momento, l'impostazione resta selezionata e Panel de Control segnala il limite senza riprovare continuamente.
* **Pulizia di Steam:** Se una libreria o un'unità di Steam non è disponibile, puoi comunque pulire i dati verificati dei giochi installati sulle altre unità. I dati che non possono essere identificati in modo sicuro restano protetti.
* **Cuffie Bluetooth:** Con l'equalizzatore attivo, l'audio passa automaticamente alle cuffie Bluetooth quando le colleghi e mantiene i volumi corretti quando vengono scollegate o ricollegate.
* **Nome del plugin:** L'elenco dei plugin di Decky mostra subito il nome localizzato di Panel de Control, senza visualizzare brevemente prima il nome in spagnolo.

### Deutsch

* **Leistung auf Lenovo Legion:** Auf unterstützten Geräten wird die manuelle TDP-Einstellung am Netzteil nicht mehr durch einen fehlerhaften Firmware-Wert begrenzt. Du kannst den sicheren Höchstwert des Geräts wählen; wenn Stromversorgung oder Firmware ihn gerade nicht akzeptieren, bleibt deine Auswahl erhalten und Panel de Control weist auf die Begrenzung hin, ohne es fortlaufend erneut zu versuchen.
* **Steam-Bereinigung:** Wenn eine Steam-Bibliothek oder ein Laufwerk nicht verfügbar ist, kannst du weiterhin die bestätigten Daten installierter Spiele auf den übrigen Laufwerken bereinigen. Daten, die sich nicht sicher zuordnen lassen, bleiben geschützt.
* **Bluetooth-Kopfhörer:** Bei aktiviertem Equalizer wechselt die Audioausgabe beim Verbinden automatisch zu den Bluetooth-Kopfhörern und behält beim Trennen oder erneuten Verbinden die richtigen Lautstärken bei.
* **Plugin-Name:** In Deckys Plugin-Liste erscheint der lokalisierte Name von Panel de Control jetzt sofort, ohne zuvor kurz den spanischen Namen anzuzeigen.

### Português (Brasil)

* **Potência no Lenovo Legion:** Nos dispositivos compatíveis, o TDP manual com o carregador conectado não fica mais limitado por um valor incorreto do firmware. Você pode escolher o máximo seguro do aparelho; se a alimentação ou o firmware não aceitar naquele momento, a configuração permanece selecionada e o Painel de Controle informa a limitação sem tentar aplicá-la repetidamente.
* **Limpeza do Steam:** Se uma biblioteca ou unidade do Steam não estiver disponível, ainda será possível limpar os dados verificados dos jogos instalados nas outras unidades. Os dados que não puderem ser identificados com segurança continuarão protegidos.
* **Fones de ouvido Bluetooth:** Com o equalizador ativado, o áudio passa automaticamente para os fones Bluetooth quando eles são conectados e mantém os volumes corretos ao desconectar ou reconectar.
* **Nome do plugin:** A lista de plugins do Decky agora mostra imediatamente o nome localizado do Painel de Controle, sem exibir primeiro, por alguns instantes, o nome em espanhol.

## [0.54.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.54.1...panel-de-control-v0.54.2) (2026-09-20)


### Español

* **Limpieza:** Si Steam no puede leer los accesos directos de juegos externos, la limpieza ya no queda bloqueada: puedes revisar por AppID y seleccionar manualmente los datos que no se identifican, mientras las bibliotecas que no se pueden comprobar siguen protegidas. ([#706](https://github.com/Hooandee/panel-de-control/pull/706))
* **Reportes:** Cuando la interfaz de Steam o Decky falla o se reinicia, los reportes incluyen ahora señales seguras para investigarlo sin adjuntar registros completos ni datos privados. ([#708](https://github.com/Hooandee/panel-de-control/pull/708))

### English

* **Cleanup:** If Steam cannot read non-Steam shortcuts, Cleanup is no longer blocked: unidentified data can be reviewed by AppID and selected manually, while libraries that cannot be verified remain protected. ([#706](https://github.com/Hooandee/panel-de-control/pull/706))
* **Reports:** When the Steam or Decky frontend crashes or restarts, reports now include safe diagnostic signals without attaching full logs or private data. ([#708](https://github.com/Hooandee/panel-de-control/pull/708))

### Italiano

* **Pulizia:** Se Steam non riesce a leggere i collegamenti dei giochi esterni, la pulizia non viene più bloccata: i dati non identificati possono essere controllati tramite AppID e selezionati manualmente, mentre le librerie che non possono essere verificate restano protette. ([#706](https://github.com/Hooandee/panel-de-control/pull/706))
* **Segnalazioni:** Quando l'interfaccia di Steam o Decky si arresta o si riavvia, le segnalazioni includono ora indicatori diagnostici sicuri senza allegare registri completi o dati privati. ([#708](https://github.com/Hooandee/panel-de-control/pull/708))

### Deutsch

* **Bereinigung:** Wenn Steam Verknüpfungen externer Spiele nicht lesen kann, wird die Bereinigung nicht mehr blockiert: Nicht erkannte Daten lassen sich per AppID prüfen und manuell auswählen, während nicht überprüfbare Bibliotheken geschützt bleiben. ([#706](https://github.com/Hooandee/panel-de-control/pull/706))
* **Berichte:** Wenn die Steam- oder Decky-Oberfläche abstürzt oder neu startet, enthalten Berichte jetzt sichere Diagnosesignale, ohne vollständige Protokolle oder private Daten anzuhängen. ([#708](https://github.com/Hooandee/panel-de-control/pull/708))

### Português (Brasil)

* **Limpeza:** Se o Steam não conseguir ler os atalhos de jogos externos, a limpeza não ficará mais bloqueada: os dados não identificados poderão ser revisados pelo AppID e selecionados manualmente, enquanto bibliotecas que não possam ser verificadas continuarão protegidas. ([#706](https://github.com/Hooandee/panel-de-control/pull/706))
* **Relatórios:** Quando a interface do Steam ou do Decky falhar ou reiniciar, os relatórios passarão a incluir sinais de diagnóstico seguros, sem anexar registros completos nem dados privados. ([#708](https://github.com/Hooandee/panel-de-control/pull/708))

## [0.54.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.54.0...panel-de-control-v0.54.1) (2026-09-20)


### Español

* **Limpieza:** Los juegos y las versiones de Proton instalados en una tarjeta microSD vuelven a aparecer correctamente, sin el error que impedía acceder a la unidad. Antes de limpiar, Panel de Control comprueba de nuevo la tarjeta para no borrar nada si se ha retirado o ha cambiado. ([#700](https://github.com/Hooandee/panel-de-control/pull/700))

### English

* **Cleanup:** Games and Proton versions installed on a microSD card now appear correctly again, without the error that prevented access to the drive. Before cleaning, Panel de Control checks the card again so nothing is deleted if it has been removed or changed. ([#700](https://github.com/Hooandee/panel-de-control/pull/700))

### Italiano

* **Pulizia:** I giochi e le versioni di Proton installati su una scheda microSD tornano a essere visualizzati correttamente, senza l'errore che impediva di accedere all'unità. Prima della pulizia, Panel de Control controlla di nuovo la scheda per evitare di eliminare dati se è stata rimossa o modificata. ([#700](https://github.com/Hooandee/panel-de-control/pull/700))

### Deutsch

* **Bereinigung:** Spiele und Proton-Versionen auf einer microSD-Karte werden wieder korrekt angezeigt, ohne den Fehler, der den Zugriff auf das Laufwerk verhindert hat. Vor der Bereinigung prüft Panel de Control die Karte erneut, damit nichts gelöscht wird, wenn sie entfernt oder verändert wurde. ([#700](https://github.com/Hooandee/panel-de-control/pull/700))

### Português (Brasil)

* **Limpeza:** Jogos e versões do Proton instalados em um cartão microSD voltam a aparecer corretamente, sem o erro que impedia o acesso à unidade. Antes da limpeza, o Painel de Controle verifica o cartão novamente para não apagar nada caso ele tenha sido removido ou alterado. ([#700](https://github.com/Hooandee/panel-de-control/pull/700))

## [0.54.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.53.0...panel-de-control-v0.54.0) (2026-09-20)


### Español

* **Auto-TDP:** Reconstruido para alcanzar con rapidez los FPS que elijas y reducir después el consumo de forma progresiva, evitando oscilaciones innecesarias. Puedes indicar cualquier objetivo de FPS y un TDP inicial, tanto globalmente como por juego, y el ajuste continúa funcionando con el panel cerrado.
* **Auto-TDP:** Los menús de Steam, las superposiciones, los emuladores y las aplicaciones de terceros reciben potencia cuando la necesitan, sin quedarse atrapados en valores mínimos. El sistema aprende un buen punto de partida para cada juego y, al desactivarlo, vuelve a respetar tus perfiles manuales.
* **Auto-TDP:** El dial muestra un único valor automático claro, acompañado de un halo y una escala azul a morado, sin exponer los picos internos que podían resultar confusos. También mejora la disposición en espacios compactos y amplía el soporte seguro para GPU Intel Xe y MSI Claw 8 AI+.

### English

* **Auto-TDP:** Rebuilt to reach your chosen frame rate quickly and then reduce power gradually, avoiding unnecessary oscillation. You can set any FPS target and a starting TDP globally or per game, and adjustment continues while the panel is closed.
* **Auto-TDP:** Steam menus, overlays, emulators, and third-party applications now receive power when they need it instead of becoming stuck at minimum values. The system learns a suitable starting point for each game and returns to your manual profiles when disabled.
* **Auto-TDP:** The dial now presents one clear automatic value with a halo and a blue-to-purple scale, without exposing potentially confusing internal boost peaks. This release also improves compact layouts and extends safe support for Intel Xe GPUs and the MSI Claw 8 AI+.

### Italiano

* **Auto-TDP:** Ricostruito per raggiungere rapidamente il frame rate scelto e ridurre poi la potenza in modo graduale, evitando oscillazioni inutili. Puoi impostare qualsiasi obiettivo FPS e un TDP iniziale a livello globale o per singolo gioco; la regolazione continua anche con il pannello chiuso.
* **Auto-TDP:** I menu di Steam, gli overlay, gli emulatori e le applicazioni di terze parti ricevono potenza quando ne hanno bisogno, senza rimanere bloccati sui valori minimi. Il sistema apprende un punto di partenza adatto per ogni gioco e, quando viene disattivato, torna a rispettare i profili manuali.
* **Auto-TDP:** Il quadrante mostra ora un unico valore automatico chiaro, accompagnato da un alone e da una scala dal blu al viola, senza esporre picchi interni potenzialmente fuorvianti. Questa versione migliora inoltre la disposizione negli spazi compatti ed estende il supporto sicuro alle GPU Intel Xe e a MSI Claw 8 AI+.

### Deutsch

* **Auto-TDP:** Neu aufgebaut, um die gewählte Bildrate schnell zu erreichen und die Leistung anschließend schrittweise zu senken, ohne unnötige Schwankungen. Du kannst ein beliebiges FPS-Ziel und einen anfänglichen TDP-Wert global oder pro Spiel festlegen; die Regelung läuft auch bei geschlossenem Panel weiter.
* **Auto-TDP:** Steam-Menüs, Overlays, Emulatoren und Drittanbieter-Apps erhalten nun bei Bedarf genügend Leistung, statt auf Minimalwerten hängen zu bleiben. Das System lernt einen geeigneten Ausgangspunkt für jedes Spiel und berücksichtigt nach dem Deaktivieren wieder deine manuellen Profile.
* **Auto-TDP:** Das Einstellrad zeigt jetzt einen einzigen klaren Automatikwert mit Leuchteffekt und einer Skala von Blau bis Violett, ohne potenziell verwirrende interne Boost-Spitzen einzublenden. Außerdem wurde die Darstellung bei wenig Platz verbessert und die sichere Unterstützung für Intel-Xe-GPUs und den MSI Claw 8 AI+ erweitert.

### Português (Brasil)

* **Auto-TDP:** Reconstruído para alcançar rapidamente a taxa de quadros escolhida e depois reduzir a potência de forma gradual, evitando oscilações desnecessárias. Você pode definir qualquer meta de FPS e um TDP inicial de forma global ou por jogo; o ajuste continua funcionando mesmo com o painel fechado.
* **Auto-TDP:** Menus do Steam, sobreposições, emuladores e aplicativos de terceiros agora recebem potência quando precisam, sem ficar presos em valores mínimos. O sistema aprende um ponto de partida adequado para cada jogo e volta a respeitar seus perfis manuais quando é desativado.
* **Auto-TDP:** O mostrador agora apresenta um único valor automático claro, acompanhado de um halo e uma escala do azul ao roxo, sem exibir picos internos que poderiam causar confusão. Esta versão também melhora o layout em espaços compactos e amplia o suporte seguro para GPUs Intel Xe e o MSI Claw 8 AI+.

## [0.53.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.52.1...panel-de-control-v0.53.0) (2026-09-19)


### Español

* **Rendimiento de Steam:** La sección Potencia incorpora los controles de rendimiento de Steam para ajustar el límite de FPS y los hercios, el VRR, el desgarro, el sombreado variable y el escalado —modo, filtro y nitidez— sin salir de Panel de Control. Muestra solo las opciones compatibles, usa automáticamente el perfil global o el del juego abierto y se puede ocultar, ordenar o añadir a vistas personalizadas.
* **Reportes:** Antes de abrir el formulario puedes elegir claramente entre informar de un problema y proponer una función. Las dos opciones son grandes, accesibles y navegables con mando; si cambias de tipo, Panel de Control conserva el texto y el área que ya habías seleccionado.

### English

* **Steam performance:** The Power section now includes Steam's performance controls for adjusting the FPS limit and refresh rate, VRR, tearing, variable-rate shading, and scaling —mode, filter, and sharpness— without leaving Panel de Control. It shows only supported options, automatically uses the global profile or the running game's profile, and can be hidden, reordered, or added to custom views.
* **Reports:** Before opening the form, you can now clearly choose between reporting a problem and proposing a feature. Both options are large, accessible, and controller-friendly; if you switch type, Panel de Control keeps the text and area you already selected.

### Italiano

* **Prestazioni di Steam:** La sezione Potenza include ora i controlli delle prestazioni di Steam per regolare il limite FPS e la frequenza di aggiornamento, il VRR, il tearing, l'ombreggiatura variabile e il ridimensionamento —modalità, filtro e nitidezza— senza uscire da Panel de Control. Mostra solo le opzioni supportate, usa automaticamente il profilo globale o quello del gioco in esecuzione e può essere nascosta, riordinata o aggiunta alle viste personalizzate.
* **Segnalazioni:** Prima di aprire il modulo, ora puoi scegliere chiaramente se segnalare un problema o proporre una funzionalità. Le due opzioni sono grandi, accessibili e navigabili con il controller; se cambi tipo, Panel de Control conserva il testo e l'area che avevi già selezionato.

### Deutsch

* **Steam-Leistung:** Im Bereich Leistung stehen jetzt die Leistungsregler von Steam für FPS-Limit und Bildwiederholrate, VRR, Tearing, variable Schattierung sowie Skalierung —Modus, Filter und Schärfe— direkt in Panel de Control bereit. Es werden nur unterstützte Optionen angezeigt, automatisch das globale Profil oder das Profil des laufenden Spiels verwendet, und der Bereich lässt sich ausblenden, neu anordnen oder eigenen Ansichten hinzufügen.
* **Berichte:** Vor dem Öffnen des Formulars kannst du jetzt eindeutig zwischen dem Melden eines Problems und dem Vorschlagen einer Funktion wählen. Beide Optionen sind groß, barrierearm und mit dem Controller bedienbar; beim Wechsel des Typs behält Panel de Control den bereits eingegebenen Text und den ausgewählten Bereich bei.

### Português (Brasil)

* **Desempenho do Steam:** A seção Potência agora inclui os controles de desempenho do Steam para ajustar o limite de FPS e a taxa de atualização, o VRR, o tearing, o sombreamento variável e a escala —modo, filtro e nitidez— sem sair do Painel de Controle. Ela mostra apenas as opções compatíveis, usa automaticamente o perfil global ou o perfil do jogo em execução e pode ser ocultada, reordenada ou adicionada a visualizações personalizadas.
* **Relatórios:** Antes de abrir o formulário, agora você pode escolher claramente entre relatar um problema e propor um recurso. As duas opções são grandes, acessíveis e navegáveis com o controle; ao mudar o tipo, o Painel de Controle mantém o texto e a área que você já havia selecionado.

## [0.52.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.52.0...panel-de-control-v0.52.1) (2026-09-17)


### Español

* **Steam Deck:** Corrige una regresión del soporte para overclock que podía mostrar y solicitar límites PPT superiores a 15 W en una Deck sin modificar. Las Deck originales vuelven a respetar su techo de 15 W en todos los raíles y en el dial; las unidades overclockeadas conservan el límite detectado por la máquina. ([#677](https://github.com/Hooandee/panel-de-control/pull/677))

### English

* **Steam Deck:** Fixes a regression in overclock support that could display and request PPT limits above 15 W on an unmodified Deck. Stock Decks once again respect their 15 W ceiling across all rails and on the dial, while overclocked units retain the limit detected from the device. ([#677](https://github.com/Hooandee/panel-de-control/pull/677))

### Italiano

* **Steam Deck:** Corregge una regressione nel supporto all'overclock che poteva mostrare e richiedere limiti PPT superiori a 15 W su una Deck non modificata. Le Deck originali tornano a rispettare il limite di 15 W su tutti i rail e sul quadrante, mentre le unità overcloccate mantengono il limite rilevato dal dispositivo. ([#677](https://github.com/Hooandee/panel-de-control/pull/677))

### Deutsch

* **Steam Deck:** Behebt eine Regression in der Overclock-Unterstützung, durch die auf einer unveränderten Deck PPT-Limits über 15 W angezeigt und angefordert werden konnten. Unveränderte Decks halten wieder die 15-W-Obergrenze für alle Rails und im Einstellrad ein; übertaktete Geräte behalten das vom Gerät erkannte Limit. ([#677](https://github.com/Hooandee/panel-de-control/pull/677))

### Português (Brasil)

* **Steam Deck:** Corrige uma regressão no suporte a overclock que podia exibir e solicitar limites PPT acima de 15 W em um Deck sem modificações. Decks originais voltam a respeitar o teto de 15 W em todos os trilhos e no mostrador, enquanto unidades com overclock mantêm o limite detectado pelo dispositivo. ([#677](https://github.com/Hooandee/panel-de-control/pull/677))

## [0.52.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.51.0...panel-de-control-v0.52.0) (2026-09-16)


### Español

* Panel de Control estrena **Dashboard**, una pantalla de inicio con tarjetas para entrar directamente en Potencia, Pantalla, Sonido y las demás secciones. Si prefieres moverte por pestañas, puedes seguir usando ese modo. En ambos he cuidado la navegación con mando: la selección se ve con más claridad, el desplazamiento acompaña al control seleccionado y, al volver al Dashboard, recuperas la tarjeta desde la que entraste.
* Ahora puedes tener tus controles habituales a mano desde el **menú rápido de Steam (QAM)**. Ancla una sección de Panel de Control o una vista creada por ti, colócala donde te resulte cómoda y oculta las entradas de Steam que no uses. Así puedes abrir, por ejemplo, Potencia directamente desde el QAM. El acceso a Decky sigue siempre disponible.
* En Ajustes encontrarás dos opciones para organizarlo todo. **Configurar el QAM** permite elegir y ordenar esos accesos directos. **Personalizar la interfaz** sirve para elegir entre Dashboard y Pestañas, ordenar u ocultar secciones y bloques, crear tus propias vistas y ajustar la apariencia de Panel de Control. Tus preferencias se conservan al actualizar.

### English

* Panel de Control introduces **Dashboard**, a home screen with cards that take you straight to Power, Display, Sound, and the other sections. If you prefer tabs, that navigation mode is still available. I have improved controller navigation in both modes: selections are easier to see, scrolling keeps the selected control in view, and returning to Dashboard takes you back to the card you opened.
* You can now keep your everyday controls within reach in **Steam's Quick Access Menu (QAM)**. Pin a Panel de Control section or a view you created, put it where it suits you, and hide Steam entries you do not use. For example, you can open Power directly from the QAM. Decky always remains accessible.
* Settings now has two options to help you organize everything. **Configure QAM** lets you choose and reorder those shortcuts. **Customize interface** lets you choose Dashboard or Tabs, reorder or hide sections and blocks, create your own views, and adjust how Panel de Control looks. Your preferences are preserved when updating.

### Italiano

* Panel de Control introduce **Dashboard**, una schermata iniziale con riquadri per accedere direttamente a Potenza, Schermo, Suono e alle altre sezioni. Se preferisci navigare con le schede, puoi continuare a usare quella modalità. In entrambe ho migliorato la navigazione con il controller: la selezione è più visibile, lo scorrimento mantiene in vista il controllo selezionato e, tornando al Dashboard, ritrovi il riquadro da cui sei partito.
* Ora puoi tenere i controlli che usi più spesso a portata di mano nel **menu di accesso rapido di Steam (QAM)**. Fissa una sezione di Panel de Control o una vista creata da te, spostala dove ti è più comodo e nascondi le voci di Steam che non usi. Puoi, ad esempio, aprire Potenza direttamente dal QAM. L'accesso a Decky rimane sempre disponibile.
* Nelle impostazioni trovi due opzioni per organizzare tutto. **Configura il QAM** permette di scegliere e riordinare queste scorciatoie. **Personalizza l'interfaccia** permette di scegliere tra Dashboard e schede, riordinare o nascondere sezioni e blocchi, creare le tue viste e modificare l'aspetto di Panel de Control. Le tue preferenze vengono mantenute durante l'aggiornamento.

### Deutsch

* Panel de Control erhält ein **Dashboard**: eine Startseite mit Kacheln, über die du direkt zu Leistung, Anzeige, Ton und den anderen Bereichen gelangst. Wenn du lieber Tabs nutzt, steht dir diese Navigation weiterhin zur Verfügung. Ich habe die Controller-Bedienung in beiden Ansichten verbessert: Die Auswahl ist deutlicher sichtbar, das ausgewählte Bedienelement bleibt beim Scrollen im Bild, und beim Zurückkehren zum Dashboard landest du wieder auf der ursprünglichen Kachel.
* Häufig verwendete Funktionen kannst du jetzt direkt im **Steam-Schnellzugriffsmenü (QAM)** bereithalten. Hefte einen Bereich von Panel de Control oder eine selbst erstellte Ansicht an, verschiebe den Eintrag an die gewünschte Stelle und blende nicht benötigte Steam-Einträge aus. So kannst du beispielsweise Leistung direkt aus dem QAM öffnen. Decky bleibt dabei immer erreichbar.
* In den Einstellungen findest du zwei Möglichkeiten, alles nach deinen Wünschen anzuordnen. Unter **QAM konfigurieren** wählst und sortierst du diese Verknüpfungen. Unter **Oberfläche anpassen** wechselst du zwischen Dashboard und Tabs, sortierst Bereiche und Blöcke oder blendest sie aus, erstellst eigene Ansichten und passt das Aussehen von Panel de Control an. Deine Einstellungen bleiben beim Aktualisieren erhalten.

### Português (Brasil)

* O Painel de Controle estreia o **Dashboard**, uma tela inicial com cartões para acessar diretamente Potência, Tela, Som e as outras seções. Se você prefere navegar por abas, pode continuar usando esse modo. Nos dois, melhorei a navegação com controle: a seleção fica mais visível, a rolagem mantém o item selecionado na tela e, ao voltar ao Dashboard, você retorna ao cartão de onde saiu.
* Agora você pode deixar os controles que mais usa à mão no **menu de acesso rápido do Steam (QAM)**. Fixe uma seção do Painel de Controle ou uma visualização criada por você, coloque-a onde for mais prático e oculte as entradas do Steam que não usa. Assim, você pode abrir Potência diretamente pelo QAM, por exemplo. O acesso ao Decky continua sempre disponível.
* Nas configurações, você encontra duas opções para organizar tudo. **Configurar o QAM** permite escolher e ordenar esses atalhos. **Personalizar a interface** permite escolher entre Dashboard e abas, ordenar ou ocultar seções e blocos, criar suas próprias visualizações e ajustar a aparência do Painel de Controle. Suas preferências são mantidas ao atualizar.

## [0.51.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.50.0...panel-de-control-v0.51.0) (2026-09-16)


### Español

* **Steam Deck:** Las unidades overclockeadas dejan de estar limitadas a 15 W: Panel de Control detecta el límite configurado por la máquina y lo usa en el control manual, Auto-TDP y los presets. El dial muestra una etiqueta de overclock para distinguirlas de una Steam Deck original. Las Deck sin modificar conservan su límite y comportamiento habituales.

### English

* **Steam Deck:** Overclocked units are no longer capped at 15 W: Panel de Control detects the limit configured by the device and uses it for manual control, Auto-TDP, and presets. The dial displays an overclock badge to distinguish them from a stock Steam Deck. Unmodified Decks keep their usual limit and behavior.

### Italiano

* **Steam Deck:** Le unità overcloccate non sono più limitate a 15 W: Panel de Control rileva il limite configurato dal dispositivo e lo usa per il controllo manuale, Auto-TDP e i preset. Il quadrante mostra un'etichetta di overclock per distinguerle da una Steam Deck originale. Le Deck non modificate mantengono il limite e il comportamento abituali.

### Deutsch

* **Steam Deck:** Übertaktete Geräte werden nicht mehr auf 15 W begrenzt: Panel de Control erkennt das auf dem Gerät konfigurierte Limit und verwendet es für die manuelle Steuerung, Auto-TDP und Presets. Das Einstellrad kennzeichnet den Overclock, um diese Geräte von einem unveränderten Steam Deck zu unterscheiden. Nicht modifizierte Decks behalten ihr gewohntes Limit und Verhalten.

### Português (Brasil)

* **Steam Deck:** Unidades com overclock deixam de ficar limitadas a 15 W: o Painel de Controle detecta o limite configurado pelo dispositivo e o usa no controle manual, no Auto-TDP e nas predefinições. O mostrador exibe um selo de overclock para diferenciá-las de um Steam Deck original. Decks não modificados mantêm o limite e o comportamento habituais.

## [0.50.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.49.2...panel-de-control-v0.50.0) (2026-09-16)


### Español

* **Idiomas:** Panel de Control está ahora completamente disponible en portugués de Brasil en toda la aplicación, el glosario, las actualizaciones y las notas de versión. El selector de idioma pasa a ser un menú compacto que conserva visible la bandera de cada idioma. Esta versión también mejora la legibilidad de las acciones largas en Potencia y unifica la etiqueta «Experimental» en TDP con batería baja, Auto-TDP y HUD.

### English

* **Languages:** Panel de Control is now fully available in Brazilian Portuguese throughout the app, glossary, updates, and release notes. The language selector is now a compact menu that keeps each language's flag visible. This release also improves the readability of long actions in Power and uses one consistent “Experimental” label for low-battery TDP, Auto-TDP, and the HUD.

### Italiano

* **Lingue:** Panel de Control è ora completamente disponibile in portoghese brasiliano nell'app, nel glossario, negli aggiornamenti e nelle note di rilascio. Il selettore della lingua è ora un menu compatto che mantiene visibile la bandiera di ogni lingua. Questa versione migliora inoltre la leggibilità delle azioni più lunghe in Potenza e uniforma l'etichetta «Sperimentale» per TDP con batteria scarica, Auto-TDP e HUD.

### Deutsch

* **Sprachen:** Panel de Control ist jetzt in der gesamten App, im Glossar, bei Aktualisierungen und in den Versionshinweisen vollständig auf brasilianischem Portugiesisch verfügbar. Die Sprachauswahl ist nun ein kompaktes Menü, in dem die Flagge jeder Sprache sichtbar bleibt. Außerdem sind längere Aktionen unter Leistung besser lesbar, und TDP bei niedrigem Akkustand, Auto-TDP sowie HUD verwenden dieselbe einheitliche Kennzeichnung „Experimentell“.

### Português (Brasil)

* **Idiomas:** O Painel de Controle agora está totalmente disponível em português do Brasil em todo o aplicativo, no glossário, nas atualizações e nas notas de versão. O seletor de idioma agora é um menu compacto que mantém a bandeira de cada idioma visível. Esta versão também melhora a legibilidade de ações mais longas em Potência e padroniza o selo “Experimental” para TDP com bateria baixa, Auto-TDP e HUD.

## [0.49.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.49.1...panel-de-control-v0.49.2) (2026-09-15)

### Español

* **Temas:** Los ocho interruptores de estilización de Gallery aparecen juntos al final de los ajustes, con un título y una breve descripción que ayudan a elegir en qué partes de Steam se aplica el tema.

### English

* **Themes:** Gallery's eight styling toggles now appear together at the end of the settings, with a heading and a short description to help you choose which parts of Steam use the theme.

### Italiano

* **Temi:** Gli otto interruttori di stile di Gallery sono ora raggruppati alla fine delle impostazioni, con un titolo e una breve descrizione per aiutarti a scegliere a quali parti di Steam applicare il tema.

### Deutsch

* **Themes:** Die acht Schalter für die Gestaltung mit Gallery stehen jetzt gemeinsam am Ende der Einstellungen. Eine Überschrift und eine kurze Beschreibung helfen dir bei der Auswahl, welche Bereiche von Steam das Theme verwenden.

### Português (Brasil)

* **Temas:** Os oito controles de estilo do Gallery agora ficam agrupados no fim das configurações, com um título e uma breve descrição para ajudar você a escolher em quais partes do Steam o tema será aplicado.

## 0.49.1 (2026-09-15)

### Español

* **CPU:** Corrige los bloqueos al cambiar Turbo Boost con una frecuencia manual en equipos AMD e Intel. Conserva el ajuste elegido y permite volver al modo automático sin que los controles de CPU queden atascados.

### English

* **CPU:** Fixes controls getting stuck when changing Turbo Boost with a manual frequency on AMD and Intel devices. Preserves the selected setting and allows switching back to automatic mode normally.

### Italiano

* **CPU:** Risolve i blocchi quando si cambia Turbo Boost con una frequenza manuale sui dispositivi AMD e Intel. Mantiene l'impostazione scelta e permette di tornare alla modalità automatica senza bloccare i controlli della CPU.

### Deutsch

* **CPU:** Behebt blockierte CPU-Regler beim Umschalten von Turbo Boost mit manuell eingestellter Frequenz auf AMD- und Intel-Geräten. Die gewählte Einstellung bleibt erhalten, und der Wechsel zurück in den Automatikmodus funktioniert wieder.

### Português (Brasil)

* **CPU:** Corrige o travamento dos controles ao alterar o Turbo Boost com uma frequência manual em dispositivos AMD e Intel. Mantém a configuração escolhida e permite voltar normalmente ao modo automático.

## [0.49.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.48.1...panel-de-control-v0.49.0) (2026-09-15)


### Español

* **Limpieza:** Estrena un espacio para recuperar almacenamiento desde el modo Gaming sin complicaciones. Muestra cuánto ocupan los datos de cada juego, las capturas y las versiones personalizadas de Proton que ya no se usan; permite elegir varios elementos y decidir exactamente qué borrar. Panel de Control señala qué elementos merece la pena revisar sin seleccionarlos por ti, protege los datos en uso o que no puede comprobar y avisa antes de eliminar prefijos que podrían contener partidas sin Steam Cloud. Steam puede volver a crear la Shader Cache al lanzar el juego. ([#646](https://github.com/Hooandee/panel-de-control/pull/646))

### English

* **Cleanup:** Introduces a simple way to reclaim storage directly from Gaming Mode. It shows how much space is used by each game's data, captures, and unused custom Proton versions, lets you select several items, and gives you precise control over what is removed. Panel de Control suggests items worth reviewing without selecting anything for you, protects data that is in use or cannot be verified, and warns before removing prefixes that may contain saves without Steam Cloud. Steam may rebuild the Shader Cache when the game is launched. ([#646](https://github.com/Hooandee/panel-de-control/pull/646))

### Italiano

* **Pulizia:** Introduce un modo semplice per recuperare spazio direttamente dalla modalità Gaming. Mostra quanto occupano i dati di ogni gioco, le catture e le versioni personalizzate di Proton non più utilizzate, permette di selezionare più elementi e di decidere con precisione cosa eliminare. Panel de Control segnala gli elementi che vale la pena controllare senza selezionare nulla al posto tuo, protegge i dati in uso o che non può verificare e avvisa prima di eliminare prefissi che potrebbero contenere salvataggi senza Steam Cloud. Steam può ricreare la Shader Cache all'avvio del gioco. ([#646](https://github.com/Hooandee/panel-de-control/pull/646))

### Deutsch

* **Bereinigung:** Bietet eine einfache Möglichkeit, direkt im Gaming-Modus Speicherplatz freizugeben. Die Ansicht zeigt den Speicherbedarf der Daten einzelner Spiele, der Aufnahmen und nicht mehr verwendeter benutzerdefinierter Proton-Versionen, erlaubt die Auswahl mehrerer Einträge und gibt dir die volle Kontrolle darüber, was entfernt wird. Panel de Control weist auf prüfenswerte Einträge hin, ohne etwas automatisch auszuwählen, schützt verwendete oder nicht überprüfbare Daten und warnt vor dem Löschen von Präfixen, die Spielstände ohne Steam Cloud enthalten könnten. Steam kann den Shader Cache beim Starten des Spiels neu erstellen. ([#646](https://github.com/Hooandee/panel-de-control/pull/646))

### Português (Brasil)

* **Limpeza:** Traz uma forma simples de recuperar espaço diretamente pelo Modo de Jogo. Mostra quanto espaço os dados de cada jogo, as capturas e as versões personalizadas do Proton que não estão mais em uso ocupam, permite selecionar vários itens e dá controle total sobre o que será excluído. O Painel de Controle sugere itens que vale a pena revisar sem selecionar nada por você, protege dados em uso ou que não podem ser verificados e avisa antes de excluir prefixos que podem conter arquivos de salvamento sem Steam Cloud. O Steam pode recriar o cache de shaders quando o jogo for iniciado. ([#646](https://github.com/Hooandee/panel-de-control/pull/646))

## [0.48.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.48.0...panel-de-control-v0.48.1) (2026-09-14)


### Español

* **HUD:** Al mostrar el HUD, Panel de Control activa automáticamente la superposición de rendimiento de Steam si estaba apagada y confirma que el cambio se ha aplicado. Conserva cualquier nivel de detalle que ya estuviera activo y, si Steam vuelve a ocultar la superposición, ofrece una acción para recuperarla y añade su estado a los reportes para facilitar el diagnóstico.

### English

* **HUD:** When showing the HUD, Panel de Control automatically enables Steam's performance overlay if it was off and confirms that the change was applied. It preserves any overlay detail level that was already active and, if Steam hides the overlay again, offers an action to restore it and adds its state to reports for easier diagnosis.

### Italiano

* **HUD:** Quando mostra l'HUD, Panel de Control attiva automaticamente l'overlay delle prestazioni di Steam se era disattivato e conferma che la modifica è stata applicata. Mantiene invariato qualsiasi livello di dettaglio già attivo e, se Steam nasconde nuovamente l'overlay, offre un'azione per ripristinarlo e aggiunge il suo stato ai report per facilitare la diagnosi.

### Deutsch

* **HUD:** Beim Einblenden des HUD aktiviert Panel de Control automatisch das Leistungs-Overlay von Steam, falls es ausgeschaltet war, und bestätigt die erfolgreiche Änderung. Eine bereits aktive Detailstufe bleibt erhalten. Falls Steam das Overlay erneut ausblendet, bietet Panel de Control eine Aktion zur Wiederherstellung an und fügt den Status zur einfacheren Diagnose den Berichten hinzu.

## [0.48.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.47.1...panel-de-control-v0.48.0) (2026-09-13)


### Español

* **Batería:** Añade «Carga completa temporal» para cargar una vez hasta el 100 % sin perder el límite habitual. Al completarse la carga, al apagar la opción o tras 24 horas, Panel de Control restaura automáticamente el límite guardado. Solo aparece en equipos compatibles.

### English

* **Battery:** Adds “Temporary full charge” to charge once to 100% without losing the usual limit. When charging completes, the option is turned off or 24 hours pass, Panel de Control automatically restores the saved limit. It only appears on compatible devices.

### Italiano

* **Batteria:** Aggiunge «Carica completa temporanea» per caricare una volta fino al 100% senza perdere il limite abituale. Al termine della ricarica, quando l'opzione viene disattivata o dopo 24 ore, Panel de Control ripristina automaticamente il limite salvato. Appare solo sui dispositivi compatibili.

### Deutsch

* **Akku:** Fügt „Temporäre Vollladung“ hinzu, um einmal bis 100 % zu laden, ohne das übliche Ladelimit zu verlieren. Wenn der Akku voll ist, die Option ausgeschaltet wird oder 24 Stunden verstrichen sind, stellt Panel de Control das gespeicherte Limit automatisch wieder her. Die Option erscheint nur auf kompatiblen Geräten.

## [0.47.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.47.0...panel-de-control-v0.47.1) (2026-09-12)


### Español

* **GPD Win Mini 2025:** Evita que el TDP parezca subir solo al elegir menos de 20 W. Como el firmware de este modelo no admite valores inferiores, Panel de Control limita el ajuste, los perfiles y los presets personalizados al rango real de 20–35 W, corrige automáticamente los valores antiguos al actualizar y muestra un aviso breve al llegar al mínimo. Las demás máquinas conservan sus límites anteriores. ([#632](https://github.com/Hooandee/panel-de-control/pull/632))

### English

* **GPD Win Mini 2025:** Prevents the TDP from appearing to rise on its own when selecting less than 20 W. Because this model's firmware does not accept lower values, Panel de Control limits the setting, profiles and custom presets to the actual 20–35 W range, automatically corrects older values during an update and shows a brief notice at the minimum. Other devices keep their previous limits. ([#632](https://github.com/Hooandee/panel-de-control/pull/632))

### Italiano

* **GPD Win Mini 2025:** Evita che il TDP sembri aumentare da solo quando si seleziona meno di 20 W. Poiché il firmware di questo modello non accetta valori inferiori, Panel de Control limita l'impostazione, i profili e i preset personalizzati all'intervallo reale di 20–35 W, corregge automaticamente i valori precedenti durante l'aggiornamento e mostra un breve avviso quando si raggiunge il minimo. Gli altri dispositivi mantengono i limiti precedenti. ([#632](https://github.com/Hooandee/panel-de-control/pull/632))

### Deutsch

* **GPD Win Mini 2025:** Verhindert, dass der TDP scheinbar von selbst ansteigt, wenn weniger als 20 W ausgewählt werden. Da die Firmware dieses Modells niedrigere Werte nicht zulässt, begrenzt Panel de Control die Einstellung, Profile und benutzerdefinierten Presets auf den tatsächlichen Bereich von 20–35 W, korrigiert ältere Werte beim Aktualisieren automatisch und zeigt am Minimum einen kurzen Hinweis an. Die Grenzwerte anderer Geräte bleiben unverändert. ([#632](https://github.com/Hooandee/panel-de-control/pull/632))

## [0.47.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.46.3...panel-de-control-v0.47.0) (2026-09-12)

### Español

* **TDP:** Añade una opción experimental para mantener el valor elegido cuando la batería baja al 20 % o menos. Viene desactivada y solo aparece en equipos compatibles.

### English

* **TDP:** Adds an experimental option to keep the selected value when the battery drops to 20% or less. It is off by default and only appears on compatible devices.

### Italiano

* **TDP:** Aggiunge un'opzione sperimentale per mantenere il valore scelto quando la batteria scende al 20% o meno. È disattivata per impostazione predefinita e appare solo sui dispositivi compatibili.

### Deutsch

* **TDP:** Fügt eine experimentelle Option hinzu, die den gewählten Wert beibehält, wenn der Akkustand auf 20 % oder weniger fällt. Sie ist standardmäßig deaktiviert und wird nur auf kompatiblen Geräten angezeigt.

## [0.46.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.46.2...panel-de-control-v0.46.3) (2026-09-11)

### Español

* **Legion Go 2:** Recupera el control de TDP en el modelo 83N0 cuando el firmware tarda en reflejar los nuevos límites o una transacción anterior lo dejó bloqueado.

### English

* **Legion Go 2:** Restores TDP control on model 83N0 when firmware takes time to reflect new limits or a previous transaction left it locked.

### Italiano

* **Legion Go 2:** Ripristina il controllo del TDP sul modello 83N0 quando il firmware tarda a mostrare i nuovi limiti o una transazione precedente lo ha lasciato bloccato.

### Deutsch

* **Legion Go 2:** Stellt die TDP-Steuerung beim Modell 83N0 wieder her, wenn die Firmware neue Grenzwerte verzögert anzeigt oder eine frühere Transaktion sie gesperrt hat.

## [0.46.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.46.1...panel-de-control-v0.46.2) (2026-09-11)


### Español

* **GPD Win Mini 2025:** Recupera el control manual de TDP entre 20 y 35 W cuando el firmware solo permite leer el límite sostenido. Auto-TDP y el límite experimental de 55 W permanecen desactivados en esta ruta.

### English

* **GPD Win Mini 2025:** Restores manual TDP control between 20 and 35 W when the firmware only exposes the sustained-limit readback. Auto-TDP and the experimental 55 W limit remain disabled on this path.

### Italiano

* **GPD Win Mini 2025:** Ripristina il controllo manuale del TDP tra 20 e 35 W quando il firmware consente di leggere solo il limite sostenuto. Auto-TDP e il limite sperimentale di 55 W restano disattivati in questo percorso.

### Deutsch

* **GPD Win Mini 2025:** Stellt die manuelle TDP-Steuerung zwischen 20 und 35 W wieder her, wenn die Firmware nur den dauerhaften Grenzwert auslesen lässt. Auto-TDP und das experimentelle 55-W-Limit bleiben auf diesem Pfad deaktiviert.

## [0.46.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.46.0...panel-de-control-v0.46.1) (2026-09-10)


### Español

* **Temas:** Permite instalar temas sin exigir una versión concreta de CSS Loader, siempre que esté instalado, habilitado y pueda gestionar temas correctamente. Evita bloqueos falsos cuando su versión no puede identificarse.

### English

* **Themes:** Allows themes to be installed without requiring a specific CSS Loader version, provided it is installed, enabled, and can manage themes correctly. Prevents false compatibility blocks when its version cannot be identified.

### Italiano

* **Temi:** Consente di installare i temi senza richiedere una versione specifica di CSS Loader, purché sia installato, abilitato e possa gestire correttamente i temi. Evita falsi blocchi di compatibilità quando la versione non può essere identificata.

### Deutsch

* **Themes:** Ermöglicht die Installation von Themes, ohne eine bestimmte CSS-Loader-Version vorauszusetzen, sofern CSS Loader installiert und aktiviert ist und Themes korrekt verwalten kann. Verhindert fälschliche Kompatibilitätssperren, wenn seine Version nicht erkannt werden kann.

## [0.46.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.45.0...panel-de-control-v0.46.0) (2026-09-10)


### Español

* **Reportes:** Permite elegir entre «Un problema» y «Una petición o idea» antes de enviar un reporte. Cada tipo adapta las preguntas y el texto de ayuda para que puedas explicar mejor qué falla o qué te gustaría añadir.
* **Legion Go S:** Evita que el control de TDP quede bloqueado en el modelo 83L3 cuando el firmware reajusta los límites al restaurar un perfil de energía.

### English

* **Reports:** Lets you choose between “A problem” and “A request or idea” before submitting a report. Each type adapts the questions and guidance so you can better explain what is broken or what you would like added.
* **Legion Go S:** Prevents TDP control from remaining locked on model 83L3 when the firmware recalculates the limits while restoring a power profile.

### Italiano

* **Segnalazioni:** Permette di scegliere tra «Un problema» e «Una richiesta o un'idea» prima di inviare una segnalazione. Ogni tipo adatta le domande e il testo di aiuto per spiegare meglio cosa non funziona o cosa vorresti aggiungere.
* **Legion Go S:** Evita che il controllo del TDP rimanga bloccato sul modello 83L3 quando il firmware ricalcola i limiti durante il ripristino di un profilo energetico.

### Deutsch

* **Berichte:** Du kannst vor dem Senden zwischen „Ein Problem“ und „Einen Wunsch oder eine Idee“ wählen. Fragen und Hilfetexte passen sich an, damit du genauer beschreiben kannst, was nicht funktioniert oder was du dir zusätzlich wünschst.
* **Legion Go S:** Verhindert, dass die TDP-Steuerung beim Modell 83L3 gesperrt bleibt, wenn die Firmware beim Wiederherstellen eines Energieprofils die Grenzwerte neu berechnet.

## [0.45.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.44.1...panel-de-control-v0.45.0) (2026-09-09)


### Español

* **Límite de carga:** Añade controles independientes para ocultarlo o desactivarlo desde Personalizar > Sistema > Batería. Al desactivar este control o el módulo Sistema, Panel de Control deja de gestionar el límite para que el sistema recupere el control. Tu ajuste queda guardado y se restaura cuando vuelves a activarlo.

### English

* **Charge limit:** Adds independent controls to hide or disable it under Customize > System > Battery. Disabling this control or the System module makes Panel de Control stop managing the limit so the system regains control. Your setting remains saved and is restored when you enable it again.

### Italiano

* **Limite di carica:** Aggiunge controlli separati per nasconderlo o disattivarlo in Personalizza > Sistema > Batteria. Disattivando questo controllo o il modulo Sistema, Panel de Control smette di gestire il limite e restituisce il controllo al sistema. L’impostazione resta salvata e viene ripristinata quando lo riattivi.

### Deutsch

* **Ladelimit:** Fügt unter Anpassen > System > Akku separate Bedienelemente zum Ausblenden und Deaktivieren hinzu. Wenn du diese Steuerung oder das Systemmodul deaktivierst, verwaltet Panel de Control das Ladelimit nicht mehr und gibt die Kontrolle an das System zurück. Deine Einstellung bleibt gespeichert und wird beim erneuten Aktivieren wiederhergestellt.

## [0.44.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.44.0...panel-de-control-v0.44.1) (2026-09-08)


### Español

* **TDP:** Recupera el control de TDP en ROG Xbox Ally con Bazzite.

### English

* **TDP:** Restores TDP control on ROG Xbox Ally with Bazzite.

### Italiano

* **TDP:** Ripristina il controllo del TDP su ROG Xbox Ally con Bazzite.

### Deutsch

* **TDP:** Stellt die TDP-Steuerung auf der ROG Xbox Ally mit Bazzite wieder her.

## [0.44.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.43.0...panel-de-control-v0.44.0) (2026-09-08)


### Español

* **TDP de bajo consumo:** Permite elegir desde 3 W y conserva el valor solicitado aunque el firmware aplique temporalmente un mínimo superior.
* **Legion Go 2 y Bazzite:** Recupera el control de TDP cuando deja de aparecer después de actualizar o reiniciar.

### English

* **Low-power TDP:** Allows values from 3 W and keeps the requested value even when the firmware temporarily applies a higher minimum.
* **Legion Go 2 and Bazzite:** Restores TDP control when it disappears after an update or restart.

### Italiano

* **TDP a basso consumo:** Consente valori a partire da 3 W e conserva quello richiesto anche quando il firmware applica temporaneamente un minimo superiore.
* **Legion Go 2 e Bazzite:** Ripristina il controllo TDP quando scompare dopo un aggiornamento o un riavvio.

### Deutsch

* **Niedrige TDP:** Erlaubt Werte ab 3 W und behält den gewünschten Wert bei, auch wenn die Firmware vorübergehend einen höheren Mindestwert anwendet.
* **Legion Go 2 und Bazzite:** Stellt die TDP-Steuerung wieder her, wenn sie nach einem Update oder Neustart nicht mehr angezeigt wird.

## [0.43.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.42.0...panel-de-control-v0.43.0) (2026-09-08)


### Español

* **Idiomas:** Añade alemán como idioma completo de Panel de Control y mantiene el español como predeterminado. El selector, la detección del idioma de Steam, la preferencia guardada, el glosario, el actualizador y las notas de versión pasan a cubrir español, inglés, italiano y alemán.

### English

* **Languages:** Adds German as a fully supported language in Panel de Control while keeping Spanish as the default. The language selector, Steam language detection, saved preference, glossary, updater, and release notes now cover Spanish, English, Italian, and German.

### Italiano

* **Lingue:** Aggiunge il tedesco tra le lingue pienamente supportate da Panel de Control e mantiene lo spagnolo come predefinito. Il selettore, il rilevamento della lingua di Steam, la preferenza salvata, il glossario, il sistema di aggiornamento e le note di versione ora coprono spagnolo, inglese, italiano e tedesco.

### Deutsch

* **Sprachen:** Fügt Deutsch als vollständig unterstützte Sprache im Kontrollzentrum hinzu. Spanisch bleibt die Standardsprache. Sprachauswahl, Erkennung der Steam-Sprache, gespeicherte Spracheinstellung, Glossar, Update-Funktion und Versionshinweise unterstützen jetzt Spanisch, Englisch, Italienisch und Deutsch.

## [0.42.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.41.0...panel-de-control-v0.42.0) (2026-09-07)


### Español

* **Anatase y TDP:** Convierte Anatase en una plataforma de primera clase y elige en cada máquina el backend de TDP disponible. En ROG Ally coordina la propiedad con HHD para que nunca escriban ambos a la vez, restaura exactamente los límites al devolver el control y se recupera de reinicios sin tocar el hardware si HHD sigue al mando. Añade rutas específicas para interfaces ASUS, AMD DPTC y MSI Claw A8 sin cambiar las rutas existentes de SteamOS, Bazzite y CachyOS. Validado físicamente en ROG Ally RC71L; AMD DPTC y MSI Claw A8 permanecen experimentales. ([#578](https://github.com/Hooandee/panel-de-control/pull/578))

### English

* **Anatase and TDP:** Makes Anatase a first-class platform and selects the available TDP backend for each device. On ROG Ally, ownership is coordinated with HHD so both never write at the same time, limits are restored exactly when control is returned, and restarts recover without touching the hardware while HHD remains in charge. Dedicated routes are added for ASUS interfaces, AMD DPTC, and MSI Claw A8 without changing the existing SteamOS, Bazzite, or CachyOS routes. Physically validated on ROG Ally RC71L; AMD DPTC and MSI Claw A8 remain experimental. ([#578](https://github.com/Hooandee/panel-de-control/pull/578))

### Italiano

* **Anatase e TDP:** Rende Anatase una piattaforma di prima classe e seleziona per ogni dispositivo il backend TDP disponibile. Su ROG Ally coordina la proprietà con HHD affinché non scrivano mai entrambi contemporaneamente, ripristina esattamente i limiti quando restituisce il controllo e recupera dopo un riavvio senza toccare l’hardware se HHD è ancora responsabile. Aggiunge percorsi dedicati per le interfacce ASUS, AMD DPTC e MSI Claw A8 senza modificare quelli esistenti di SteamOS, Bazzite e CachyOS. Convalidato fisicamente su ROG Ally RC71L; AMD DPTC e MSI Claw A8 restano sperimentali. ([#578](https://github.com/Hooandee/panel-de-control/pull/578))

### Deutsch

* **Anatase und TDP:** Macht Anatase zu einer vollständig unterstützten Plattform und wählt für jedes Gerät das verfügbare TDP-Backend. Auf der ROG Ally wird die Zuständigkeit mit HHD abgestimmt, damit nie beide gleichzeitig schreiben. Bei der Rückgabe der Steuerung werden die Grenzwerte exakt wiederhergestellt, und nach Neustarts erholt sich das System, ohne die Hardware anzutasten, solange HHD weiterhin zuständig ist. Fügt eigene Pfade für ASUS-Schnittstellen, AMD DPTC und MSI Claw A8 hinzu, ohne die bestehenden Pfade für SteamOS, Bazzite oder CachyOS zu verändern. Physisch auf der ROG Ally RC71L validiert; AMD DPTC und MSI Claw A8 bleiben experimentell. ([#578](https://github.com/Hooandee/panel-de-control/pull/578))

## [0.41.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.40.0...panel-de-control-v0.41.0) (2026-09-07)


### Español

* **Nuevas máquinas:** Añade soporte para Steam Machine (Fremont), OneXPlayer Super X, Zotac Gaming Zone, ROG Flow Z13, OneXPlayer F1/OneXFly, GPD Win Mini 2025 y AYANEO 3. Incluye límites de TDP adaptados a cada modelo, controles específicos cuando están disponibles y detección segura en SteamOS, Bazzite 43, Bazzite 44 y CachyOS. Las máquinas que todavía no se han podido validar físicamente se muestran como experimentales.

### English

* **New devices:** Adds support for Steam Machine (Fremont), OneXPlayer Super X, Zotac Gaming Zone, ROG Flow Z13, OneXPlayer F1/OneXFly, GPD Win Mini 2025, and AYANEO 3. This includes model-specific TDP limits, dedicated controls when available, and safe detection across SteamOS, Bazzite 43, Bazzite 44, and CachyOS. Machines that could not yet be physically validated are shown as experimental.

### Italiano

* **Nuovi dispositivi:** Aggiunge il supporto per Steam Machine (Fremont), OneXPlayer Super X, Zotac Gaming Zone, ROG Flow Z13, OneXPlayer F1/OneXFly, GPD Win Mini 2025 e AYANEO 3. Include limiti TDP specifici per ogni modello, controlli dedicati quando disponibili e un rilevamento sicuro su SteamOS, Bazzite 43, Bazzite 44 e CachyOS. Le macchine che non è stato ancora possibile convalidare fisicamente vengono indicate come sperimentali.

### Deutsch

* **Neue Geräte:** Unterstützt jetzt Steam Machine (Fremont), OneXPlayer Super X, Zotac Gaming Zone, ROG Flow Z13, OneXPlayer F1/OneXFly, GPD Win Mini 2025 und AYANEO 3. Dazu gehören modellspezifische TDP-Grenzwerte, eigene Bedienelemente, sofern verfügbar, sowie eine sichere Erkennung unter SteamOS, Bazzite 43, Bazzite 44 und CachyOS. Geräte, die noch nicht physisch validiert werden konnten, sind als experimentell gekennzeichnet.

## [0.40.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.39.0...panel-de-control-v0.40.0) (2026-09-06)


### Español

* **OneXPlayer Super X:** Añade soporte experimental para reconocer el modelo y ajustar su TDP entre 15 y 55 W, con hasta 75 W cuando está conectado a un cargador. La pantalla AMOLED se identifica como OLED para ocultar el ajuste «Aspecto OLED». El modo Frost Bay de 120 W y HDR no se habilitan en esta primera versión. ([#496](https://github.com/Hooandee/panel-de-control/pull/496)) ([9017304](https://github.com/Hooandee/panel-de-control/commit/90173049d0f8683abda516ed7e58f31a9ab50029))

### English

* **OneXPlayer Super X:** Adds experimental support to recognise the model and adjust its TDP from 15 to 55 W, with up to 75 W while connected to a charger. Its AMOLED display is identified as OLED, so the “OLED Look” option is hidden. The 120 W Frost Bay mode and HDR are not enabled in this initial release. ([#496](https://github.com/Hooandee/panel-de-control/pull/496)) ([9017304](https://github.com/Hooandee/panel-de-control/commit/90173049d0f8683abda516ed7e58f31a9ab50029))

### Italiano

* **OneXPlayer Super X:** Aggiunge il supporto sperimentale per riconoscere il modello e regolare il TDP da 15 a 55 W, fino a 75 W quando è collegato a un alimentatore. Il display AMOLED viene identificato come OLED, quindi l’opzione «Aspetto OLED» viene nascosta. La modalità Frost Bay da 120 W e l’HDR non sono abilitati in questa prima versione. ([#496](https://github.com/Hooandee/panel-de-control/pull/496)) ([9017304](https://github.com/Hooandee/panel-de-control/commit/90173049d0f8683abda516ed7e58f31a9ab50029))

### Deutsch

* **OneXPlayer Super X:** Fügt experimentelle Unterstützung hinzu, um das Modell zu erkennen und seine TDP zwischen 15 und 55 W einzustellen. Mit angeschlossenem Netzteil sind bis zu 75 W möglich. Das AMOLED-Display wird als OLED erkannt, sodass die Einstellung „OLED-Look“ ausgeblendet bleibt. Der 120-W-Modus Frost Bay und HDR sind in dieser ersten Version noch nicht aktiviert. ([#496](https://github.com/Hooandee/panel-de-control/pull/496)) ([9017304](https://github.com/Hooandee/panel-de-control/commit/90173049d0f8683abda516ed7e58f31a9ab50029))

## [0.39.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.38.0...panel-de-control-v0.39.0) (2026-09-06)


### Español

* **Parámetros:** Añade MAKO a los parámetros de lanzamiento disponibles cuando Panel de Control detecta `mako-run`. Puedes activarlo desde la ficha de cada juego para que Steam lo inicie mediante MAKO sin reemplazar las demás opciones configuradas. ([#513](https://github.com/Hooandee/panel-de-control/pull/513)) ([f80fda7](https://github.com/Hooandee/panel-de-control/commit/f80fda788de1032e1c187c98a1f2c46dbe0f0dd7))

### English

* **Launch options:** Adds MAKO to the available launch options when Panel de Control detects `mako-run`. You can enable it from each game's detail view so Steam launches it through MAKO without replacing other configured options. ([#513](https://github.com/Hooandee/panel-de-control/pull/513)) ([f80fda7](https://github.com/Hooandee/panel-de-control/commit/f80fda788de1032e1c187c98a1f2c46dbe0f0dd7))

### Italiano

* **Opzioni di avvio:** Aggiunge MAKO alle opzioni di avvio disponibili quando Panel de Control rileva `mako-run`. Puoi attivarlo dalla scheda di ciascun gioco affinché Steam lo avvii tramite MAKO senza sostituire le altre opzioni configurate. ([#513](https://github.com/Hooandee/panel-de-control/pull/513)) ([f80fda7](https://github.com/Hooandee/panel-de-control/commit/f80fda788de1032e1c187c98a1f2c46dbe0f0dd7))

### Deutsch

* **Startoptionen:** Fügt MAKO zu den verfügbaren Startoptionen hinzu, sobald das Kontrollzentrum `mako-run` erkennt. Du kannst es in der Detailansicht eines Spiels aktivieren, damit Steam das Spiel über MAKO startet, ohne die übrigen Startoptionen zu ersetzen. ([#513](https://github.com/Hooandee/panel-de-control/pull/513)) ([f80fda7](https://github.com/Hooandee/panel-de-control/commit/f80fda788de1032e1c187c98a1f2c46dbe0f0dd7))

## [0.38.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.12...panel-de-control-v0.38.0) (2026-09-02)


### Español

* **Temas:** Estrena una pestaña para descubrir, instalar y gestionar temas de Hooandee directamente desde Panel de Control con CSS Loader. Desde el detalle de cada tema puedes instalarlo o actualizarlo, activarlo, configurar las 18 opciones de Gallery y eliminarlo cuando ya no lo quieras. Panel comprueba la compatibilidad e integridad del paquete antes de instalarlo y, al eliminarlo, confirma que CSS Loader lo ha retirado correctamente antes de limpiar su registro. Si CSS Loader no está disponible o está desactivado, las opciones de instalación y eliminación no se muestran. ([#520](https://github.com/Hooandee/panel-de-control/pull/520)) ([#525](https://github.com/Hooandee/panel-de-control/pull/525)) ([#526](https://github.com/Hooandee/panel-de-control/pull/526))

### English

* **Themes:** Introduces a new tab for discovering, installing, and managing themes by Hooandee directly from Panel de Control with CSS Loader. From each theme’s detail view, you can install or update it, enable it, adjust Gallery’s 18 settings, or remove it when you no longer want it. Panel checks package compatibility and integrity before installation and, when removing a theme, confirms that CSS Loader has removed it correctly before cleaning up its record. If CSS Loader is unavailable or disabled, the installation and removal options are not shown. ([#520](https://github.com/Hooandee/panel-de-control/pull/520)) ([#525](https://github.com/Hooandee/panel-de-control/pull/525)) ([#526](https://github.com/Hooandee/panel-de-control/pull/526))

### Italiano

* **Temi:** Introduce una nuova scheda per scoprire, installare e gestire i temi di Hooandee direttamente da Panel de Control con CSS Loader. Dalla vista di dettaglio puoi installare o aggiornare un tema, attivarlo, regolare le 18 opzioni di Gallery oppure rimuoverlo quando non lo vuoi più. Panel verifica la compatibilità e l’integrità del pacchetto prima dell’installazione e, durante la rimozione, controlla che CSS Loader lo abbia eliminato correttamente prima di cancellarne il record. Se CSS Loader non è disponibile o è disattivato, le opzioni di installazione e rimozione non vengono mostrate. ([#520](https://github.com/Hooandee/panel-de-control/pull/520)) ([#525](https://github.com/Hooandee/panel-de-control/pull/525)) ([#526](https://github.com/Hooandee/panel-de-control/pull/526))

### Deutsch

* **Themes:** Führt einen neuen Tab ein, über den du Hooandee Themes mit CSS Loader direkt im Kontrollzentrum entdecken, installieren und verwalten kannst. In der Detailansicht eines Themes kannst du es installieren oder aktualisieren, aktivieren, die 18 Gallery-Einstellungen anpassen oder es wieder entfernen. Das Panel prüft vor der Installation die Kompatibilität und Integrität des Pakets. Beim Entfernen bestätigt es zuerst, dass CSS Loader das Theme korrekt gelöscht hat, bevor der Eintrag bereinigt wird. Wenn CSS Loader nicht verfügbar oder deaktiviert ist, werden die Optionen zum Installieren und Entfernen nicht angezeigt. ([#520](https://github.com/Hooandee/panel-de-control/pull/520)) ([#525](https://github.com/Hooandee/panel-de-control/pull/525)) ([#526](https://github.com/Hooandee/panel-de-control/pull/526))

## [0.37.12](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.11...panel-de-control-v0.37.12) (2026-08-24)


### Español

* **TDP:** En la ROG Xbox Ally X, vuelve a aplicar automáticamente durante el juego el límite de potencia guardado para recuperar los casos en los que el consumo queda por encima de lo configurado hasta volver a mover el control. La protección solo se activa en el modelo y las interfaces ASUS confirmadas; no modifica los perfiles ni se aplica a otras ROG Ally o dispositivos.

### English

* **TDP:** On the ROG Xbox Ally X, automatically reapplies the saved power limit during gameplay to recover cases where power remains above the configured value until the control is moved again. The safeguard activates only on the confirmed model and ASUS interfaces; it does not modify profiles or apply to other ROG Ally models or devices.

### Italiano

* **TDP:** Sulla ROG Xbox Ally X, riapplica automaticamente durante il gioco il limite di potenza salvato per recuperare i casi in cui il consumo resta superiore al valore configurato finché il controllo non viene spostato di nuovo. La protezione si attiva solo sulla configurazione ASUS confermata; non modifica i profili e non si applica ad altri modelli ROG Ally o dispositivi.

## [0.37.11](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.10...panel-de-control-v0.37.11) (2026-08-19)


### Español

* **Actualizador:** Al actualizar desde una versión anterior, muestra en un único historial todas las notas de las versiones estables posteriores a la instalada hasta la más reciente y enseña solo el idioma seleccionado. Los historiales largos se pueden recorrer con el mando y, al llegar al final, el foco pasa a la acción de instalación. La comprobación y la instalación se ejecutan sin bloquear Decky y se coordinan para evitar descargas o estados duplicados. ([#502](https://github.com/Hooandee/panel-de-control/pull/502)) ([6f233ae](https://github.com/Hooandee/panel-de-control/commit/6f233aeb84bbf3bd47dfea77f6f06cca3d74f1fd))

### English

* **Updater:** When updating from an earlier version, shows a single history containing every stable release note after the installed version through the latest release, displaying only the selected language. Long histories can be scrolled with the controller, and focus moves to the install action upon reaching the end. Update checks and installation run without blocking Decky and are coordinated to prevent duplicate downloads or state. ([#502](https://github.com/Hooandee/panel-de-control/pull/502)) ([6f233ae](https://github.com/Hooandee/panel-de-control/commit/6f233aeb84bbf3bd47dfea77f6f06cca3d74f1fd))

### Italiano

* **Aggiornamento:** Durante l'aggiornamento da una versione precedente, mostra in un'unica cronologia tutte le note delle versioni stabili successive a quella installata fino alla più recente e visualizza solo la lingua selezionata. Le cronologie lunghe possono essere scorse con il controller e, una volta raggiunta la fine, il focus passa all'azione di installazione. Il controllo e l'installazione vengono eseguiti senza bloccare Decky e sono coordinati per evitare download o stati duplicati. ([#502](https://github.com/Hooandee/panel-de-control/pull/502)) ([6f233ae](https://github.com/Hooandee/panel-de-control/commit/6f233aeb84bbf3bd47dfea77f6f06cca3d74f1fd))

## [0.37.10](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.9...panel-de-control-v0.37.10) (2026-08-19)

### Español

* **Pantalla:** Todas las acciones de color —saturación, presets, Aspecto OLED, volver a nativo y ajustes avanzados— comparten ahora una previsualización segura de 15 segundos con un aviso fijo para guardar o deshacer. La caducidad confirma la reversión con el backend para que la interfaz y la pantalla no puedan quedar desincronizadas. Las operaciones quedan ligadas al juego activo y los controles vuelven a comprobar temporalmente la disponibilidad de Gamescope durante el arranque.

### English

* **Display:** Every color action—saturation, presets, OLED Look, return to native, and advanced adjustments—now shares a safe 15-second preview with a fixed prompt to save or undo. Expiry confirms the rollback with the backend so the interface and display cannot remain out of sync. Operations remain bound to the active game, and the controls temporarily recheck Gamescope availability during startup.

### Italiano

* **Schermo:** Tutte le azioni sul colore —saturazione, preset, Aspetto OLED, ritorno all'aspetto nativo e regolazioni avanzate— condividono ora un'anteprima sicura di 15 secondi con un avviso fisso per salvare o annullare. Alla scadenza, il rollback viene confermato con il backend affinché l'interfaccia e lo schermo non restino desincronizzati. Le operazioni restano legate al gioco attivo e i controlli verificano nuovamente per un periodo limitato la disponibilità di Gamescope durante l'avvio.

## [0.37.9](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.8...panel-de-control-v0.37.9) (2026-08-18)

### Español

* **TDP:** Evita falsos rechazos del TDP manual en Lenovo Legion Go S 83N6 cuando el firmware tarda unos instantes en actualizar PL1, PL2 y PL3. Panel de Control espera durante una ventana acotada a que los tres límites confirmen el cambio sin repetir escrituras. Si una lectura deja de estar disponible o los valores no convergen, informa del fallo real en lugar de confirmar el cambio por error. Los equipos ASUS que combinan la interfaz principal y la heredada siguen comprobando todas las rutas configuradas.

### English

* **TDP:** Prevents false manual TDP rejections on Lenovo Legion Go S 83N6 when the firmware takes a moment to update PL1, PL2, and PL3. Panel de Control waits for all three limits to confirm within a bounded window without repeating writes. If a readback becomes unavailable or the values do not converge, it reports the real failure instead of confirming the change by mistake. ASUS systems combining primary and legacy interfaces continue to verify every configured path.

### Italiano

* **TDP:** Evita falsi rifiuti del TDP manuale su Lenovo Legion Go S 83N6 quando il firmware impiega qualche istante ad aggiornare PL1, PL2 e PL3. Panel de Control attende per un intervallo limitato la conferma di tutti e tre i limiti senza ripetere le scritture. Se una lettura non è più disponibile o i valori non convergono, segnala l'errore reale invece di confermare per sbaglio la modifica. I sistemi ASUS che combinano l'interfaccia principale e quella legacy continuano a verificare tutti i percorsi configurati.

## [0.37.8](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.7...panel-de-control-v0.37.8) (2026-08-18)

### Español

* **QAM:** Corrige el acceso directo que podía quedar obsoleto al actualizar desde 0.37.5 a 0.37.6 con Decky 3.2.6 y abrir la lista de Decky en lugar de Panel de Control. La entrada estándar permanece siempre disponible, el icono vuelve a mostrar el panel directamente y el contenido completo solo se monta en la entrada visible. Ajustes solicita reiniciar Decky si no puede limpiar un registro obsoleto. ([#478](https://github.com/Hooandee/panel-de-control/issues/478)) ([#480](https://github.com/Hooandee/panel-de-control/issues/480))

### English

* **QAM:** Fixes the direct shortcut becoming stale when upgrading from 0.37.5 to 0.37.6 on Decky 3.2.6 and opening Decky's plugin list instead of Panel de Control. The standard entry always remains available, the icon displays the panel directly again, and full content mounts only in the visible entry. Settings asks to restart Decky when a stale registration cannot be cleared. ([#478](https://github.com/Hooandee/panel-de-control/issues/478)) ([#480](https://github.com/Hooandee/panel-de-control/issues/480))

### Italiano

* **QAM:** Corregge il collegamento diretto che poteva restare obsoleto aggiornando dalla 0.37.5 alla 0.37.6 con Decky 3.2.6 e aprire l'elenco dei plugin Decky invece di Panel de Control. La voce standard resta sempre disponibile, l'icona mostra nuovamente il pannello direttamente e il contenuto completo viene montato solo nella voce visibile. Impostazioni richiede il riavvio di Decky se non riesce a rimuovere una registrazione obsoleta. ([#478](https://github.com/Hooandee/panel-de-control/issues/478)) ([#480](https://github.com/Hooandee/panel-de-control/issues/480))

## [0.37.7](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.6...panel-de-control-v0.37.7) (2026-08-17)

### Español

* **Batería:** Separa el límite solicitado del valor leído y recupera, durante una ventana acotada, los umbrales que el firmware o el sistema restablecen después del arranque, la reanudación o un cambio de contexto. Solo la adquisición de un backend desde un estado inicialmente no compatible queda limitada a perfiles ROG y Steam Deck confirmados; la recuperación de la misma clase continúa en las rutas que ya tenían soporte. Lenovo conserva su modo booleano y MSI y los equipos genéricos no ganan soporte. Los reportes incluyen el backend, el readback y el resultado de cada comprobación sin rutas ni salida cruda. ([#479](https://github.com/Hooandee/panel-de-control/issues/479)) ([ed8e0a4](https://github.com/Hooandee/panel-de-control/commit/ed8e0a4867829ccc60e8c77d87435e324893ffc6))

### English

* **Battery:** Separates the requested charge limit from hardware readback and restores thresholds reset by firmware or the operating system within a bounded window after startup, resume, or a context change. Only acquiring a backend from an initially unsupported state is limited to confirmed ROG and Steam Deck profiles; same-class recovery remains available on previously supported paths. Lenovo keeps its boolean conservation mode, while MSI and generic devices gain no new support. Reports include the backend, readback, and each verification result without paths or raw output. ([#479](https://github.com/Hooandee/panel-de-control/issues/479)) ([ed8e0a4](https://github.com/Hooandee/panel-de-control/commit/ed8e0a4867829ccc60e8c77d87435e324893ffc6))

### Italiano

* **Batteria:** Separa il limite richiesto dal valore letto e ripristina, entro una finestra limitata, le soglie reimpostate dal firmware o dal sistema dopo l'avvio, la riattivazione o un cambio di contesto. Solo l'acquisizione di un backend da uno stato inizialmente non supportato è limitata ai profili ROG e Steam Deck confermati; il recupero della stessa classe resta disponibile nei percorsi già supportati. Lenovo mantiene la modalità di conservazione booleana, mentre MSI e i dispositivi generici non ottengono nuovo supporto. I report includono backend, valore letto e risultato di ogni verifica senza percorsi né output grezzo. ([#479](https://github.com/Hooandee/panel-de-control/issues/479)) ([ed8e0a4](https://github.com/Hooandee/panel-de-control/commit/ed8e0a4867829ccc60e8c77d87435e324893ffc6))

## [0.37.6](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.5...panel-de-control-v0.37.6) (2026-08-17)

### Español

* **QAM:** Evita que Decky duplique iconos y paneles al recargar plugins o cambiar de pestaña. Panel de Control solo usa su acceso directo cuando Decky puede reconciliar las pestañas exactamente; en caso contrario, conserva el panel completo desde la entrada estándar de Decky. Los nuevos reportes incluyen conteos QAM acotados para distinguir pestañas duplicadas de problemas de layout. Este diagnóstico no incluye texto ni identificadores de las pestañas. ([#476](https://github.com/Hooandee/panel-de-control/issues/476)) ([c7b8688](https://github.com/Hooandee/panel-de-control/commit/c7b8688b3b0858d032e5ac83b1a1193a92954efe))

### English

* **QAM:** Prevents Decky from duplicating icons and panels when plugins reload or tabs change. Panel de Control uses its direct shortcut only when Decky can reconcile tabs exactly; otherwise, the full panel remains available through the standard Decky entry. New reports include bounded QAM counts to distinguish duplicate tabs from layout problems. These diagnostics contain no tab text or identifiers. ([#476](https://github.com/Hooandee/panel-de-control/issues/476)) ([c7b8688](https://github.com/Hooandee/panel-de-control/commit/c7b8688b3b0858d032e5ac83b1a1193a92954efe))

### Italiano

* **QAM:** Impedisce a Decky di duplicare icone e pannelli durante il ricaricamento dei plugin o il cambio di scheda. Panel de Control usa il proprio accesso diretto solo quando Decky riesce a riconciliare esattamente le schede; in caso contrario, il pannello completo resta disponibile dalla voce standard di Decky. I nuovi report includono conteggi QAM limitati per distinguere le schede duplicate dai problemi di layout. Questa diagnostica non include testo né identificatori delle schede. ([#476](https://github.com/Hooandee/panel-de-control/issues/476)) ([c7b8688](https://github.com/Hooandee/panel-de-control/commit/c7b8688b3b0858d032e5ac83b1a1193a92954efe))

## [0.37.5](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.4...panel-de-control-v0.37.5) (2026-08-17)

### Español

* **TDP:** Corrige falsos rechazos del TDP manual en Lenovo Legion Go S 83L3 mientras el firmware actualiza PL1, PL2 y PL3 de forma asíncrona. Panel de Control confirma el readback durante una ventana acotada sin repetir escrituras y conserva el fallo real si los límites no convergen. Las demás variantes y backends mantienen su ruta anterior. ([#474](https://github.com/Hooandee/panel-de-control/issues/474)) ([29de32a](https://github.com/Hooandee/panel-de-control/commit/29de32a901efb4414a424a253c02fe01e6fad033))

### English

* **TDP:** Fixes false manual TDP rejections on the Lenovo Legion Go S 83L3 while the firmware updates PL1, PL2, and PL3 asynchronously. Panel de Control confirms readback within a bounded window without repeating writes and preserves the real failure if the limits do not converge. Other variants and backends keep their previous path. ([#474](https://github.com/Hooandee/panel-de-control/issues/474)) ([29de32a](https://github.com/Hooandee/panel-de-control/commit/29de32a901efb4414a424a253c02fe01e6fad033))

### Italiano

* **TDP:** Corregge i falsi rifiuti del TDP manuale su Lenovo Legion Go S 83L3 mentre il firmware aggiorna PL1, PL2 e PL3 in modo asincrono. Panel de Control conferma il readback entro una finestra limitata senza ripetere le scritture e conserva l'errore reale se i limiti non convergono. Le altre varianti e gli altri backend mantengono il percorso precedente. ([#474](https://github.com/Hooandee/panel-de-control/issues/474)) ([29de32a](https://github.com/Hooandee/panel-de-control/commit/29de32a901efb4414a424a253c02fe01e6fad033))

## [0.37.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.3...panel-de-control-v0.37.4) (2026-08-17)


### Español

* **audio:** Corrige el enrutado del ecualizador al cambiar entre altavoces, auriculares, Bluetooth, USB y HDMI. Conserva volumen y mute durante reinicios, suspensión, desconexiones y fallos, y restaura de forma segura las salidas anteriores cuando vuelven a estar disponibles. ([#469](https://github.com/Hooandee/panel-de-control/issues/469)) ([e511349](https://github.com/Hooandee/panel-de-control/commit/e51134970422864f2d9cbe0947efa0daf21a5183))

### English

* **audio:** Fixes EQ routing when switching between speakers, headphones, Bluetooth, USB, and HDMI. Volume and mute survive restarts, suspend, disconnects, and failures, while previous outputs are safely restored when they become available again. ([#469](https://github.com/Hooandee/panel-de-control/issues/469)) ([e511349](https://github.com/Hooandee/panel-de-control/commit/e51134970422864f2d9cbe0947efa0daf21a5183))

### Italiano

* **audio:** Corregge il routing dell'equalizzatore quando si passa tra altoparlanti, cuffie, Bluetooth, USB e HDMI. Volume e mute vengono preservati durante riavvii, sospensione, disconnessioni ed errori, mentre le uscite precedenti vengono ripristinate in sicurezza quando tornano disponibili. ([#469](https://github.com/Hooandee/panel-de-control/issues/469)) ([e511349](https://github.com/Hooandee/panel-de-control/commit/e51134970422864f2d9cbe0947efa0daf21a5183))

## [0.37.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.2...panel-de-control-v0.37.3) (2026-08-16)


### Español

* Mantiene sincronizados los perfiles por juego después de salir de un juego, incluso cuando Steam notifica la salida antes de actualizar internamente qué juego sigue en ejecución. ([#465](https://github.com/Hooandee/panel-de-control/pull/465)) ([663dc69](https://github.com/Hooandee/panel-de-control/commit/663dc6912a0bce7d151c510d6072dd899ee12502))

### English

* Keeps per-game profiles synchronized after exiting a game, even when Steam reports the exit before updating its internal running-game state. ([#465](https://github.com/Hooandee/panel-de-control/pull/465)) ([663dc69](https://github.com/Hooandee/panel-de-control/commit/663dc6912a0bce7d151c510d6072dd899ee12502))

### Italiano

* Mantiene sincronizzati i profili per gioco dopo l'uscita da un gioco, anche quando Steam segnala l'uscita prima di aggiornare internamente quale gioco è ancora in esecuzione. ([#465](https://github.com/Hooandee/panel-de-control/pull/465)) ([663dc69](https://github.com/Hooandee/panel-de-control/commit/663dc6912a0bce7d151c510d6072dd899ee12502))

## [0.37.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.1...panel-de-control-v0.37.2) (2026-08-16)


### Español

* Corrige los límites de TDP incorrectos en Lenovo Legion Go S cuando el firmware informa máximos falsos. Los límites reales se mantienen en otras variantes y, si faltan los atributos necesarios, se utiliza una ruta alternativa segura.

### English

* Fixes incorrect TDP limits on Lenovo Legion Go S when the firmware reports bogus maximum values. Real limits remain enforced on other variants, and a safe fallback is used when required attributes are missing.

### Italiano

* Corregge i limiti TDP errati su Lenovo Legion Go S quando il firmware segnala valori massimi non validi. I limiti reali restano applicati sulle altre varianti e, se mancano gli attributi necessari, viene utilizzato un percorso alternativo sicuro.

## [0.37.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.37.0...panel-de-control-v0.37.1) (2026-08-10)

### Español

* Corrige que el panel volviera automáticamente al principio al desplazarse hacia abajo desde el icono propio de Panel de Control en el menú de acceso rápido. El desplazamiento funciona ahora tanto con la pantalla táctil como con los mandos, mientras que el acceso mediante Decky conserva su comportamiento anterior. ([#427](https://github.com/Hooandee/panel-de-control/pull/427))

### English

* Fixes the panel automatically jumping back to the top when scrolling down from Panel de Control's own Quick Access Menu icon. Scrolling now works with both touch and controllers, while access through Decky keeps its previous behavior. ([#427](https://github.com/Hooandee/panel-de-control/pull/427))

### Italiano

* Corregge un problema per cui il pannello tornava automaticamente all'inizio scorrendo verso il basso dall'icona dedicata di Panel de Control nel menu di accesso rapido. Ora lo scorrimento funziona sia con il touchscreen sia con il controller, mentre l'accesso tramite Decky mantiene il comportamento precedente. ([#427](https://github.com/Hooandee/panel-de-control/pull/427))

## [0.37.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.36.0...panel-de-control-v0.37.0) (2026-08-09)

### Español

* Panel de Control ahora puede abrirse desde su propio icono en el menú de acceso rápido, junto a Decky.
* El acceso directo está activo por defecto y puede desactivarse desde Ajustes. Reiniciar Decky aplica el cambio.
* Si el acceso directo no está disponible, el panel completo sigue siendo accesible desde Decky.
* El contenido completo del panel solo se carga mientras está visible, reduciendo el trabajo innecesario en el QAM.

### English

* Panel de Control can now be opened from its own icon in the Quick Access Menu, next to Decky.
* The shortcut is enabled by default and can be disabled in Settings. Restarting Decky applies the change.
* If the shortcut is unavailable, the full panel remains accessible through Decky.
* The full panel content loads only while visible, reducing unnecessary QAM work.

### Italiano

* Panel de Control ora può essere aperto dalla propria icona nel menu di accesso rapido, accanto a Decky.
* L'accesso diretto è attivo per impostazione predefinita e può essere disattivato dalle Impostazioni. Il riavvio di Decky applica la modifica.
* Se l'accesso diretto non è disponibile, il pannello completo rimane accessibile tramite Decky.
* Il contenuto completo del pannello viene caricato solo quando è visibile, riducendo il lavoro non necessario nel QAM.

## [0.36.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.35.0...panel-de-control-v0.36.0) (2026-08-09)

### Español

* Panel de Control ahora puede abrirse desde su propio icono en el menú de acceso rápido, junto a Decky.
* El acceso directo está activo por defecto y puede desactivarse desde Ajustes. Reiniciar Decky aplica el cambio.
* Si el acceso directo no está disponible, el panel completo sigue siendo accesible desde Decky.
* El contenido completo del panel solo se carga mientras está visible, reduciendo el trabajo innecesario en el QAM.

### English

* Panel de Control can now be opened from its own icon in the Quick Access Menu, next to Decky.
* The shortcut is enabled by default and can be disabled in Settings. Restarting Decky applies the change.
* If the shortcut is unavailable, the full panel remains accessible through Decky.
* The full panel content loads only while visible, reducing unnecessary QAM work.

### Italiano

* Panel de Control ora può essere aperto dalla propria icona nel menu di accesso rapido, accanto a Decky.
* L'accesso diretto è attivo per impostazione predefinita e può essere disattivato dalle Impostazioni. Il riavvio di Decky applica la modifica.
* Se l'accesso diretto non è disponibile, il pannello completo rimane accessibile tramite Decky.
* Il contenuto completo del pannello viene caricato solo quando è visibile, riducendo il lavoro non necessario nel QAM.

## 0.35.0 (2026-08-09)


### Novedades / Features / Novità

* **ES:** Añade una traducción completa al italiano para toda la interfaz de Decky.
* **EN:** Add a complete Italian translation for the entire Decky interface.
* **IT:** Aggiunge una traduzione italiana completa per tutta l'interfaccia Decky.

## [0.34.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.33.0...panel-de-control-v0.34.0) (2026-08-05)


### Novedades / Features

* **ES:** Añade la activación de FSR 4 para Proton oficial y conserva las variantes compatibles con Proton-GE y Proton-CachyOS. El panel elige automáticamente el parámetro admitido por la versión de Proton y la GPU. ([#388](https://github.com/Hooandee/panel-de-control/issues/388)) ([3a1a3ad](https://github.com/Hooandee/panel-de-control/commit/3a1a3ade11e475fc9fe1c0004f22e99df1fe66da))
* **EN:** Add FSR 4 activation for official Proton while preserving the variants supported by Proton-GE and Proton-CachyOS. The panel automatically selects the parameter supported by the Proton version and GPU. ([#388](https://github.com/Hooandee/panel-de-control/issues/388)) ([3a1a3ad](https://github.com/Hooandee/panel-de-control/commit/3a1a3ade11e475fc9fe1c0004f22e99df1fe66da))

## [0.33.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.32.0...panel-de-control-v0.33.0) (2026-08-05)


### Novedades / Features

* **ES:** Añade un editor Experimental del HUD de rendimiento dentro del juego basado en MangoHud: permite elegir y ordenar métricas, ajustar el diseño y los colores, previsualizar el resultado y recargar los cambios sin reiniciar el juego. Incluye métricas de Panel de Control y protege las configuraciones externas de MangoHud. ([#248](https://github.com/Hooandee/panel-de-control/issues/248)) ([845c850](https://github.com/Hooandee/panel-de-control/commit/845c85069df832488f522286c9dd1012f0624906))
* **EN:** Add an Experimental in-game performance HUD editor powered by MangoHud: choose and reorder metrics, adjust layout and colors, preview the result, and reload changes without restarting the game. It includes Control Panel metrics and protects external MangoHud configurations. ([#248](https://github.com/Hooandee/panel-de-control/issues/248)) ([845c850](https://github.com/Hooandee/panel-de-control/commit/845c85069df832488f522286c9dd1012f0624906))

## [0.32.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.31.4...panel-de-control-v0.32.0) (2026-08-03)


### Novedades / Features

* **ES:** Añade controles de frecuencia mínima y máxima de CPU y gestión avanzada de Slow/Fast PPT para Steam Deck, con restauración segura y valores confirmados por hardware. ([#373](https://github.com/Hooandee/panel-de-control/issues/373)) ([9d245eb](https://github.com/Hooandee/panel-de-control/commit/9d245eb032bb80fc36fa7772b01871226b9e98cf))
* **EN:** Add minimum and maximum CPU frequency controls and advanced Steam Deck Slow/Fast PPT management, with safe restoration and hardware-confirmed values. ([#373](https://github.com/Hooandee/panel-de-control/issues/373)) ([9d245eb](https://github.com/Hooandee/panel-de-control/commit/9d245eb032bb80fc36fa7772b01871226b9e98cf))

## [0.31.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.31.3...panel-de-control-v0.31.4) (2026-07-27)


### Bug Fixes / Correcciones

* Make power, charge-limit, audio and controller settings recover reliably after sleep, charger changes or temporary firmware failures. Panel de Control now verifies the applied state before reporting success, preserves safe audio handoff, and adds device-scoped handling for the Legion Go S 83N6 plus live-capability controller mappings and expanded diagnostics. ([#335](https://github.com/Hooandee/panel-de-control/issues/335)) ([fffde83](https://github.com/Hooandee/panel-de-control/commit/fffde83126a91cf8655985c935ca9b9432758002))
* **ES:** Corrige varios casos en los que los ajustes de potencia, límite de carga, sonido o mandos podían dejar de aplicarse después de suspender el equipo, conectar o desconectar el cargador o cuando el firmware rechazaba un cambio temporalmente. El plugin ahora comprueba que cada ajuste se haya aplicado de verdad antes de darlo por bueno, mantiene el volumen al desactivar el ecualizador y aplica correctamente los límites de potencia de la Legion Go S 83N6. El remapeo muestra solo los botones que detecta InputPlumber y los reportes incluyen más información para localizar futuros fallos. ([#335](https://github.com/Hooandee/panel-de-control/issues/335)) ([fffde83](https://github.com/Hooandee/panel-de-control/commit/fffde83126a91cf8655985c935ca9b9432758002))

## [0.31.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.31.2...panel-de-control-v0.31.3) (2026-07-25)


### Bug Fixes / Correcciones

* Detect and explain TDP conflicts with PowerStation, and let you disable Panel de Control's TDP management so both tools do not continually overwrite each other's power limits. Problem reports now also include additional power and display diagnostics. ([#326](https://github.com/Hooandee/panel-de-control/issues/326)) ([8cd33f3](https://github.com/Hooandee/panel-de-control/commit/8cd33f39e2df47c60084eb0460d5ef5bce0f7766))
* **ES:** Detecta y explica los conflictos de TDP con PowerStation, y permite desactivar el control de TDP de Panel de Control para que ambas herramientas no sobrescriban continuamente los mismos límites de potencia. Los reportes de problemas ahora también incluyen diagnósticos adicionales de potencia y pantalla. ([#326](https://github.com/Hooandee/panel-de-control/issues/326)) ([8cd33f3](https://github.com/Hooandee/panel-de-control/commit/8cd33f39e2df47c60084eb0460d5ef5bce0f7766))

## [0.31.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.31.1...panel-de-control-v0.31.2) (2026-07-25)


### Bug Fixes / Correcciones

* Add a device-specific fallback for the GPD Win Mini 2025 when TDP adjustment or fan detection fails on newer kernels: retry power limits without the auxiliary temperature operation, and attempt to restore the existing `gpd_fan` interface while leaving older working kernels unchanged. ([#323](https://github.com/Hooandee/panel-de-control/issues/323)) ([963d20e](https://github.com/Hooandee/panel-de-control/commit/963d20ef793d90764a2d4284ba212c020f731f2d))
* **ES:** Añade una ruta alternativa específica para la GPD Win Mini 2025 cuando el ajuste de TDP o la detección del ventilador fallan en kernels nuevos: reintenta los límites de potencia sin la operación auxiliar de temperatura e intenta recuperar la interfaz `gpd_fan` existente, sin cambiar la ruta de los kernels antiguos que ya funcionan. ([#323](https://github.com/Hooandee/panel-de-control/issues/323)) ([963d20e](https://github.com/Hooandee/panel-de-control/commit/963d20ef793d90764a2d4284ba212c020f731f2d))

## [0.31.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.31.0...panel-de-control-v0.31.1) (2026-07-25)


### Bug Fixes / Correcciones

* Keep the configured TDP in effect while Panel de Control's power control is enabled, safely recovering from firmware or SteamOS changes and preserving the requested value when the hardware temporarily accepts a lower limit. The interface and problem reports now also distinguish the requested, safe and applied values. ([#319](https://github.com/Hooandee/panel-de-control/issues/319)) ([62e1991](https://github.com/Hooandee/panel-de-control/commit/62e19918cddd0de2e6525f9bf58ae651b6fa1201))
* **ES:** Mantiene activo el TDP configurado mientras el control de potencia de Panel de Control está habilitado, recuperándolo de forma segura si el firmware o SteamOS lo modifica y conservando el valor solicitado cuando el hardware solo admite temporalmente un límite inferior. La interfaz y los reportes de problemas ahora también distinguen entre el valor solicitado, el seguro y el aplicado. ([#319](https://github.com/Hooandee/panel-de-control/issues/319)) ([62e1991](https://github.com/Hooandee/panel-de-control/commit/62e19918cddd0de2e6525f9bf58ae651b6fa1201))

## [0.31.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.30.1...panel-de-control-v0.31.0) (2026-07-24)


### Features / Novedades

* Add opt-in Experimental fan control for the OneXPlayer OneXFly Apex through its embedded controller, with safe firmware handoff and expanded diagnostics for remote validation. ([#308](https://github.com/Hooandee/panel-de-control/issues/308)) ([d690409](https://github.com/Hooandee/panel-de-control/commit/d690409dc32dc4331f39b9ae3e5d8328bbf6a4f9))
* **ES:** Añade control Experimental y voluntario del ventilador de la OneXPlayer OneXFly Apex mediante su controlador integrado, con devolución segura del control al firmware y diagnósticos ampliados para la validación remota. ([#308](https://github.com/Hooandee/panel-de-control/issues/308)) ([d690409](https://github.com/Hooandee/panel-de-control/commit/d690409dc32dc4331f39b9ae3e5d8328bbf6a4f9))

## [0.30.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.30.0...panel-de-control-v0.30.1) (2026-07-24)


### Bug Fixes / Correcciones

* Fix the power (TDP) limit doing nothing on handhelds that use the bundled power tool (such as the OneXPlayer Apex): after updating from within the plugin the tool lost its permission to run, so the limit was never applied and the chip kept boosting to its maximum. ([#305](https://github.com/Hooandee/panel-de-control/issues/305)) ([6d20d68](https://github.com/Hooandee/panel-de-control/commit/6d20d686ef5144fe3839303a3ae445cf7a81fe40))
* **ES:** Corrige que el límite de potencia (TDP) no hiciera nada en las handhelds que usan la herramienta de potencia incluida (como la OneXPlayer Apex): al actualizar desde el propio plugin la herramienta perdía el permiso de ejecución, el límite nunca se aplicaba y el chip seguía subiendo a su máximo. ([#305](https://github.com/Hooandee/panel-de-control/issues/305)) ([6d20d68](https://github.com/Hooandee/panel-de-control/commit/6d20d686ef5144fe3839303a3ae445cf7a81fe40))

## [0.30.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.29.3...panel-de-control-v0.30.0) (2026-07-24)


### Features / Novedades

* Add a "Sound / equalizer" category to the problem reporter and include more audio routing detail, so sound issues (like the equalizer playing no sound) can be diagnosed. ([#299](https://github.com/Hooandee/panel-de-control/issues/299)) ([74392ba](https://github.com/Hooandee/panel-de-control/commit/74392bad378f49148a0476e98b91253367f90ca9))
* **ES:** Añade la categoría "Sonido / ecualizador" al reporte de problemas e incluye más detalle del enrutado de audio, para poder diagnosticar fallos de sonido (como que el ecualizador no suene). ([#299](https://github.com/Hooandee/panel-de-control/issues/299)) ([74392ba](https://github.com/Hooandee/panel-de-control/commit/74392bad378f49148a0476e98b91253367f90ca9))

## [0.29.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.29.2...panel-de-control-v0.29.3) (2026-07-24)


### Bug Fixes / Correcciones

* Fix the power (TDP) setting jumping to a higher value on its own and staying there, by ignoring one-off firmware spikes instead of taking them as your setting. ([#295](https://github.com/Hooandee/panel-de-control/issues/295)) ([dbe92c1](https://github.com/Hooandee/panel-de-control/commit/dbe92c1d22047efcd207df2cc53dd63fdefdc401))
* **ES:** Corrige que el ajuste de potencia (TDP) se subiera solo a un valor más alto y se quedara ahí: ahora se ignoran los picos puntuales del firmware en lugar de tomarlos como tu ajuste. ([#295](https://github.com/Hooandee/panel-de-control/issues/295)) ([dbe92c1](https://github.com/Hooandee/panel-de-control/commit/dbe92c1d22047efcd207df2cc53dd63fdefdc401))

## [0.29.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.29.1...panel-de-control-v0.29.2) (2026-07-24)


### Bug Fixes / Correcciones

* Fix the per-game power (TDP) profile staying applied to the Global profile after you quit a game, which also made Auto-TDP look like it stayed on. ([#293](https://github.com/Hooandee/panel-de-control/issues/293)) ([e16ce38](https://github.com/Hooandee/panel-de-control/commit/e16ce3839254e078f690a1a1f85d64c1562823af))
* **ES:** Corrige que el perfil de potencia (TDP) por juego se quedara aplicado en el perfil Global al salir del juego, lo que además hacía que el Auto-TDP pareciera seguir activado. ([#293](https://github.com/Hooandee/panel-de-control/issues/293)) ([e16ce38](https://github.com/Hooandee/panel-de-control/commit/e16ce3839254e078f690a1a1f85d64c1562823af))

## [0.29.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.29.0...panel-de-control-v0.29.1) (2026-07-24)


### Bug Fixes / Correcciones

* Fix the sound volume jumping to 100% every time the device boots, and re-apply your power (TDP) setting after waking from sleep. ([#291](https://github.com/Hooandee/panel-de-control/issues/291)) ([33e8a65](https://github.com/Hooandee/panel-de-control/commit/33e8a65da6101c6a8f06f90beb8d1c9ad0c5219b))
* **ES:** Corrige que el volumen del sonido saltara al 100% en cada arranque, y reaplica tu ajuste de potencia (TDP) al despertar de la suspensión. ([#291](https://github.com/Hooandee/panel-de-control/issues/291)) ([33e8a65](https://github.com/Hooandee/panel-de-control/commit/33e8a65da6101c6a8f06f90beb8d1c9ad0c5219b))

## [0.29.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.28.1...panel-de-control-v0.29.0) (2026-07-24)


### Features / Novedades

* Set a left/right balance for the sound, per output (speakers or headphones) and per game, so you can shift it toward one side. ([#282](https://github.com/Hooandee/panel-de-control/issues/282)) ([6b530e6](https://github.com/Hooandee/panel-de-control/commit/6b530e655a5e21fa8922f3a76903b9224eb6bba4))
* **ES:** Ajusta el balance izquierda/derecha del sonido, por salida (altavoces o auriculares) y por juego, para desplazarlo hacia un lado. ([#282](https://github.com/Hooandee/panel-de-control/issues/282)) ([6b530e6](https://github.com/Hooandee/panel-de-control/commit/6b530e655a5e21fa8922f3a76903b9224eb6bba4))

## [0.28.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.28.0...panel-de-control-v0.28.1) (2026-07-24)


### Bug Fixes / Errores corregidos

* Turning a launch parameter off (like MangoHud) no longer leaves a leftover behind that could keep the game from starting. ([#286](https://github.com/Hooandee/panel-de-control/issues/286)) ([add3157](https://github.com/Hooandee/panel-de-control/commit/add3157beddd2452924d623129c9c87eff8dc0b2))
* **ES:** Al desactivar un parámetro de lanzamiento (como MangoHud) ya no queda ningún resto que pudiera impedir que el juego arranque. ([#286](https://github.com/Hooandee/panel-de-control/issues/286)) ([add3157](https://github.com/Hooandee/panel-de-control/commit/add3157beddd2452924d623129c9c87eff8dc0b2))

## [0.28.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.27.0...panel-de-control-v0.28.0) (2026-07-24)


### Features / Novedades

* Create your own power presets on top of the three built-in ones, each with a name, an icon and an optional boost, and reorder, hide or delete them from a full-screen menu. ([#284](https://github.com/Hooandee/panel-de-control/issues/284)) ([38dffff](https://github.com/Hooandee/panel-de-control/commit/38dffff633ae1dcfef2f347de44f04cd053b4379))
* **ES:** Crea tus propios presets de potencia además de los tres de fábrica, cada uno con nombre, icono y boost opcional, y ordénalos, ocúltalos o bórralos desde un menú a pantalla completa. ([#284](https://github.com/Hooandee/panel-de-control/issues/284)) ([38dffff](https://github.com/Hooandee/panel-de-control/commit/38dffff633ae1dcfef2f347de44f04cd053b4379))

## [0.27.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.26.1...panel-de-control-v0.27.0) (2026-07-23)


### Features / Novedades

* The plugin's name in the Decky plugin list now follows the selected language, matching the title shown inside the panel. ([#275](https://github.com/Hooandee/panel-de-control/issues/275)) ([f5bdf22](https://github.com/Hooandee/panel-de-control/commit/f5bdf22d245fb2e351f8687fc66c2389d7dcb304))
* **ES:** El nombre del plugin en la lista de Decky ahora sigue el idioma seleccionado, igual que el título que se ve dentro del panel. ([#275](https://github.com/Hooandee/panel-de-control/issues/275)) ([f5bdf22](https://github.com/Hooandee/panel-de-control/commit/f5bdf22d245fb2e351f8687fc66c2389d7dcb304))

## [0.26.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.26.0...panel-de-control-v0.26.1) (2026-07-23)


### Bug Fixes / Errores corregidos

* Fixes fan control on handhelds with a generic fan chip (such as the GPD Win Mini and OneXPlayer), where the fan stopped responding after a recent update. ([#269](https://github.com/Hooandee/panel-de-control/issues/269)) ([1d18308](https://github.com/Hooandee/panel-de-control/commit/1d1830838973c44f8f0c26362f4df40d63b9a19d))
* **ES:** Arregla el control del ventilador en handhelds con chip de ventilador genérico (como la GPD Win Mini y OneXPlayer), donde el ventilador dejó de responder tras una actualización reciente. ([#269](https://github.com/Hooandee/panel-de-control/issues/269)) ([1d18308](https://github.com/Hooandee/panel-de-control/commit/1d1830838973c44f8f0c26362f4df40d63b9a19d))

## [0.26.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.25.3...panel-de-control-v0.26.0) (2026-07-23)


### Features / Novedades

* A new Sound tab adds a system equalizer: curated presets and a per-machine correction curve as a starting point, three simple controls (bass, voice, treble) plus a full 10-band editor with a fullscreen view, an independent curve for speakers and headphones (per game or global), a bass enhancer and volume leveling, test samples to hear the effect, and a guard that keeps you from overdriving the speakers. Works on SteamOS, Bazzite and CachyOS. ([#200](https://github.com/Hooandee/panel-de-control/issues/200)) ([e613526](https://github.com/Hooandee/panel-de-control/commit/e6135260bfb11ac3e1885839e119bf780323bbd3))
* **ES:** Una nueva pestaña Sonido añade un ecualizador del sistema: presets curados y una curva de mejora por equipo como punto de partida, tres controles simples (graves, voces, agudos) y un editor completo de 10 bandas a pantalla completa, una curva independiente para altavoces y auriculares (por juego o global), realce de graves y nivelado de volumen, muestras de prueba para oír el efecto, y una guarda que evita forzar los altavoces. Funciona en SteamOS, Bazzite y CachyOS. ([#200](https://github.com/Hooandee/panel-de-control/issues/200)) ([e613526](https://github.com/Hooandee/panel-de-control/commit/e6135260bfb11ac3e1885839e119bf780323bbd3))

## [0.25.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.25.2...panel-de-control-v0.25.3) (2026-07-23)


### Bug Fixes / Correcciones

* When another power manager (like SimpleDeckyTDP) is running, you can now turn Panel de Control's TDP control off from Settings, so the two stop fighting over the power limit. Turning it off hands control back and leaves the Power tab in a live monitoring view; it does not change your current TDP. The switch appears only on devices that can set TDP. ([#265](https://github.com/Hooandee/panel-de-control/issues/265)) ([f3d157a](https://github.com/Hooandee/panel-de-control/commit/f3d157afc7e115a9fa9675e11e8f901e0721711f))
* **ES:** Cuando hay otro gestor de energía en marcha (como SimpleDeckyTDP), ahora puedes desactivar el control de TDP de Panel de Control desde Ajustes, para que dejen de pelearse por el límite de potencia. Al desactivarlo, se cede el control y la pestaña Potencia queda en modo monitoreo; no cambia tu TDP actual. El interruptor solo aparece en equipos que pueden fijar el TDP. ([#265](https://github.com/Hooandee/panel-de-control/issues/265)) ([f3d157a](https://github.com/Hooandee/panel-de-control/commit/f3d157afc7e115a9fa9675e11e8f901e0721711f))

## [0.25.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.25.1...panel-de-control-v0.25.2) (2026-07-22)


### Bug Fixes / Correcciones

* On ASUS ROG Ally handhelds, a game could sometimes start at a far-too-high power limit instead of your saved profile, heating the device and running the fans at full. Power limits now always stay within the device's real range, and any saved profile left with an out-of-range value is corrected automatically. ([#261](https://github.com/Hooandee/panel-de-control/issues/261)) ([f5ce7f7](https://github.com/Hooandee/panel-de-control/commit/f5ce7f79c0fe7592ad8d3fbf3069bdb3a7183aba))
* **ES:** En los equipos ASUS ROG Ally, a veces un juego arrancaba con un límite de potencia disparado en vez de tu perfil guardado, calentando el equipo y poniendo los ventiladores al máximo. Ahora el límite de potencia se mantiene siempre dentro del rango real del equipo, y cualquier perfil guardado con un valor fuera de rango se corrige automáticamente. ([#261](https://github.com/Hooandee/panel-de-control/issues/261)) ([f5ce7f7](https://github.com/Hooandee/panel-de-control/commit/f5ce7f79c0fe7592ad8d3fbf3069bdb3a7183aba))

## [0.25.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.25.0...panel-de-control-v0.25.1) (2026-07-22)


### Bug Fixes / Correcciones

* The Power tab no longer disappears when TDP control is handed to another manager. It stays visible in a live monitoring view, with a button to take control back whenever you want. ([#259](https://github.com/Hooandee/panel-de-control/issues/259)) ([2e67d27](https://github.com/Hooandee/panel-de-control/commit/2e67d2747b55eb4d5a94175ca40e35a0944e825f))
* **ES:** La pestaña Potencia ya no desaparece cuando el control del TDP pasa a otro gestor. Se queda visible en modo monitoreo, con el consumo en vivo y un botón para retomar el control cuando quieras. ([#259](https://github.com/Hooandee/panel-de-control/issues/259)) ([2e67d27](https://github.com/Hooandee/panel-de-control/commit/2e67d2747b55eb4d5a94175ca40e35a0944e825f))

## [0.25.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.24.0...panel-de-control-v0.25.0) (2026-07-22)


### Features / Novedades

* The MSI Claw A8's two rear buttons (M1 and M2) can now be remapped from the Controllers tab, the same as on the other supported handhelds. ([#257](https://github.com/Hooandee/panel-de-control/issues/257)) ([2f8548a](https://github.com/Hooandee/panel-de-control/commit/2f8548a1d44a9d5f588f372dc64948aa4979b66c))
* **ES:** Los dos botones traseros de la MSI Claw A8 (M1 y M2) ya se pueden remapear desde la pestaña Mandos, igual que en el resto de equipos compatibles. ([#257](https://github.com/Hooandee/panel-de-control/issues/257)) ([2f8548a](https://github.com/Hooandee/panel-de-control/commit/2f8548a1d44a9d5f588f372dc64948aa4979b66c))

## [0.24.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.23.0...panel-de-control-v0.24.0) (2026-07-22)


### Features / Novedades

* A big upgrade to Customize interface. Every section is now built from blocks you can reorder or hide one by one, and whole modules can be turned on or off: disabling one stops that feature across the entire panel (fans return to firmware control, power management steps aside, and the CPU and charge limit go back to their defaults), while hiding it just takes it out of view. You can build your own tabs, custom views, from any blocks you like across any category, and place them anywhere in the tab order next to the built-in ones. And when there are more tabs than fit, the tab bar scrolls like a wheel with a soft fade at the edges instead of squeezing everything until it's unreadable. ([#252](https://github.com/Hooandee/panel-de-control/issues/252)) ([fc6ba12](https://github.com/Hooandee/panel-de-control/commit/fc6ba1204816f9ebc742982d8adedf43b6cb8bbf))
* **ES:** Personalizar interfaz mejora a fondo. Ahora cada sección está formada por bloques que puedes reordenar u ocultar por separado, y puedes activar o desactivar módulos completos: al desactivar uno, esa función deja de actuar en todo el panel (los ventiladores vuelven al control del firmware, la gestión de potencia deja de intervenir, y la CPU y el límite de carga regresan a sus valores por defecto); ocultarlo, en cambio, solo lo retira de la vista. También puedes crear tus propias pestañas, las vistas personalizadas, con los bloques que quieras de cualquier categoría, y situarlas en el orden que prefieras junto a las de siempre. Y cuando hay más pestañas de las que caben, la barra se desplaza en horizontal con un degradado suave en los bordes, en lugar de apretujarlas hasta que no se lean. ([#252](https://github.com/Hooandee/panel-de-control/issues/252)) ([fc6ba12](https://github.com/Hooandee/panel-de-control/commit/fc6ba1204816f9ebc742982d8adedf43b6cb8bbf))

## [0.23.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.22.0...panel-de-control-v0.23.0) (2026-07-21)


### Features / Novedades

* A new Parameters tab manages each game's launch options without touching Steam's syntax by hand. Your games show up with their cover art (Steam and non-Steam, including custom artwork), sorted by recent play, with search and sorting. Each option is a plain-language row with a switch: Proton variables (FSR4, sync, HDR, upscaling) and wrappers like MangoHud, and only the ones your game's Proton build really supports are offered. Whatever you already had set is kept. You can define your own variables to reuse across games, hide the ones you don't play, jump straight to the game you're running, and open it all from the game's library context menu. ([#206](https://github.com/Hooandee/panel-de-control/issues/206)) ([b136d2d](https://github.com/Hooandee/panel-de-control/commit/b136d2d8fec8f0ffdbb192352cbed72a3a6f6140))
* **ES:** Una nueva pestaña Parámetros gestiona las opciones de lanzamiento de cada juego sin tocar la sintaxis de Steam a mano. Tus juegos salen con su portada (de Steam y no-Steam, incluida la ilustración personalizada), ordenados por uso reciente, con buscador y ordenación. Cada opción es una fila en lenguaje claro con un interruptor: variables de Proton (FSR4, sincronización, HDR, escalado) y envoltorios como MangoHud, y solo se ofrecen las que el Proton de ese juego soporta de verdad. Se conserva lo que ya tuvieras puesto. Puedes definir tus propias variables reutilizables entre juegos, ocultar los que no juegas, saltar directo al juego que tengas en marcha, y abrirlo todo desde el menú contextual del juego en la biblioteca. ([#206](https://github.com/Hooandee/panel-de-control/issues/206)) ([b136d2d](https://github.com/Hooandee/panel-de-control/commit/b136d2d8fec8f0ffdbb192352cbed72a3a6f6140))

## [0.22.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.21.0...panel-de-control-v0.22.0) (2026-07-19)


### Features / Novedades

* The experimental fan control (the Legion Go S, and the software-driven fans on the Steam Deck and others) is now safe and honest. A half-finished write can no longer leave the fan stopped with the firmware locked out, so there's no thermal risk if a write fails partway. Handing the fan back to the firmware is double-checked against the chip, and the plugin only says it's driving the fan when the hardware really is, never on a write the firmware refused. The "restart fan control" button now shows on every device where the fan can get stuck, not just the Go S, and it can't fire twice or get stuck itself. ([#238](https://github.com/Hooandee/panel-de-control/issues/238)) ([97b0b12](https://github.com/Hooandee/panel-de-control/commit/97b0b12caff54634d8dc5d468d98ca73ac666902))
* **ES:** El control experimental de ventilador (la Legion Go S, y los ventiladores por software de la Steam Deck y otros) ahora es seguro y honesto. Una escritura a medias ya no puede dejar el ventilador parado con el firmware bloqueado, así que no hay riesgo térmico si una escritura falla a mitad. La vuelta al control del firmware se comprueba contra el chip, y el plugin solo dice que está llevando el ventilador cuando el hardware lo está de verdad, nunca ante una escritura que el firmware rechazó. El botón de "reiniciar control del ventilador" ahora aparece en todos los equipos donde el ventilador puede atascarse, no solo la Go S, y no se dispara dos veces ni se queda colgado. ([#238](https://github.com/Hooandee/panel-de-control/issues/238)) ([97b0b12](https://github.com/Hooandee/panel-de-control/commit/97b0b12caff54634d8dc5d468d98ca73ac666902))

## [0.21.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.20.1...panel-de-control-v0.21.0) (2026-07-19)


### Features / Novedades

* The Legion Go S now reaches its real TDP ceiling, 33W on battery and 40W on the charger, instead of stopping short. The Power tab gets a "reset to default" link that puts TDP back to your device's default value, global or per game. And the plugin now follows your system language: with Steam in English it starts in English and shows as "Control Panel", while any other language stays in Spanish, and a manual choice always wins. It also tidies a stray line under the experimental fan control on the Go S. ([#236](https://github.com/Hooandee/panel-de-control/issues/236)) ([d9e922a](https://github.com/Hooandee/panel-de-control/commit/d9e922a72efc44acd28e43d90ad8ac326c21b616))
* **ES:** La Legion Go S ahora llega a su techo real de TDP, 33W en batería y 40W con el cargador, en vez de quedarse corta. La pestaña Potencia gana un enlace de "restablecer al valor predeterminado" que devuelve el TDP al valor por defecto de tu equipo, global o por juego. Y el plugin ahora sigue el idioma del sistema: con Steam en inglés arranca en inglés y se muestra como "Control Panel", mientras que en cualquier otro idioma sigue en español, y tu elección manual siempre manda. Además limpia una línea que sobraba bajo el control experimental de ventilador en la Go S. ([#236](https://github.com/Hooandee/panel-de-control/issues/236)) ([d9e922a](https://github.com/Hooandee/panel-de-control/commit/d9e922a72efc44acd28e43d90ad8ac326c21b616))

## [0.20.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.20.0...panel-de-control-v0.20.1) (2026-07-18)


### Bug Fixes / Correcciones

* The TDP slider reaches your machine's real maximum again. On several handhelds it could get stuck below the top (a Legion Go S locked at 15W, a ROG Ally X capped at 25W even with the charger connected) because the plugin read the firmware limit once at startup and kept a low reading forever. Now the range comes from your device's known values, the firmware limit is read live, and what actually gets applied always follows what the hardware accepts. Unplugging the charger no longer leaves the TDP stuck low either. ([#216](https://github.com/Hooandee/panel-de-control/issues/216)) ([c9be207](https://github.com/Hooandee/panel-de-control/commit/c9be2079b73556d3c2d7c4c489a214bc78755a0a))
* **ES:** El deslizador de TDP vuelve a llegar al máximo real de tu equipo. En varias consolas se quedaba por debajo del tope (una Legion Go S clavada en 15W, una ROG Ally X limitada a 25W incluso con el cargador conectado) porque el plugin leía el límite del firmware una vez al arrancar y se quedaba con una lectura baja para siempre. Ahora el rango sale de los valores conocidos de tu equipo, el límite del firmware se lee en vivo, y lo que se aplica sigue siempre lo que el hardware acepta. Desenchufar el cargador tampoco deja el TDP atascado bajo. ([#216](https://github.com/Hooandee/panel-de-control/issues/216)) ([c9be207](https://github.com/Hooandee/panel-de-control/commit/c9be2079b73556d3c2d7c4c489a214bc78755a0a))

## [0.20.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.19.0...panel-de-control-v0.20.0) (2026-07-17)


### Features / Novedades

* Panel de Control now spots when another power manager is running (Handheld Daemon or SimpleDeckyTDP) and takes charge instead of quietly fighting it, which was the real reason a game could run worse than with another tool. The first time it finds a conflict it asks, full screen, whether to turn the others off; if you leave it for later, a card in the Power tab keeps a one-tap button for each rival (all reversible) until only one manager is left. A new TDP control switch in Settings lets you hand power management to whatever tool you prefer, and while it's off (or on a machine that can't set TDP, like a desktop) the Power tab just monitors. Turning on Auto-TDP now shows a one-time note about what to expect. ([#214](https://github.com/Hooandee/panel-de-control/issues/214)) ([17a55ef](https://github.com/Hooandee/panel-de-control/commit/17a55ef8a51b36d3263a864754b3357a04fade24))
* **ES:** Panel de Control ahora detecta cuando hay otro gestor de energía en marcha (Handheld Daemon o SimpleDeckyTDP) y toma el mando en vez de pelearse con él por detrás, que era la razón real de que un juego fuera peor que con otra herramienta. La primera vez que encuentra un conflicto te pregunta, a pantalla completa, si apagar los demás; si lo dejas para luego, una tarjeta en la pestaña Potencia mantiene un botón por cada rival (todo reversible) hasta que solo quede un gestor. Un nuevo interruptor Control de TDP en Ajustes te deja ceder la gestión a la herramienta que prefieras, y mientras está apagado (o en un equipo que no puede fijar el TDP, como un sobremesa) la pestaña Potencia solo monitoriza. Al activar Auto-TDP ahora se muestra un aviso único de qué esperar. ([#214](https://github.com/Hooandee/panel-de-control/issues/214)) ([17a55ef](https://github.com/Hooandee/panel-de-control/commit/17a55ef8a51b36d3263a864754b3357a04fade24))

## [0.19.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.18.0...panel-de-control-v0.19.0) (2026-07-15)


### Features / Novedades

* The whole panel is now fully usable with a controller. Whatever the cursor is on shows a clear colored outline and glow, across every section and the full-screen dialogs, so you no longer need the touchscreen. Switching tabs with L1/R1 carries the focus along, and read-only screens like the glossary scroll with the d-pad. You can also pick the panel's accent color from a palette under Customize interface, and it survives reboots. ([#201](https://github.com/Hooandee/panel-de-control/issues/201)) ([7740403](https://github.com/Hooandee/panel-de-control/commit/77404037c998f2e14a8c25573690fa28317bc193))
* **ES:** Ya puedes manejar todo el panel con el mando. El elemento en el que está el cursor se marca con un borde y un brillo de color, en todas las secciones y en las ventanas a pantalla completa, así que ya no hace falta la pantalla táctil. Al cambiar de pestaña con L1/R1 el foco te sigue, y las pantallas de solo lectura como el glosario se recorren con la cruceta. Además puedes elegir el color de acento del panel desde una paleta en Personalizar interfaz, y se mantiene tras reiniciar. ([#201](https://github.com/Hooandee/panel-de-control/issues/201)) ([7740403](https://github.com/Hooandee/panel-de-control/commit/77404037c998f2e14a8c25573690fa28317bc193))

## [0.18.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.17.0...panel-de-control-v0.18.0) (2026-07-14)


### Features / Novedades

* Global and per-game now work the same everywhere. Power (TDP, auto-TDP, GPU clock, boost mode), Fans, Display (color, calibration, HDR) and CPU (SMT, boost, active cores) each get a Global / game switch, and controller remaps are per-game on InputPlumber. Pick Global and the running game follows your global profile; pick the game and it uses its own, and switching never deletes either. A new "Per-game profiles" panel in Settings shows what you've set for each game, section by section, and lets you reset one back to global. Non-Steam games keep their profile across relaunches. This is a big release that touched every section, so if something that worked before now behaves oddly, please report it from Settings. ([#175](https://github.com/Hooandee/panel-de-control/issues/175)) ([881831e](https://github.com/Hooandee/panel-de-control/commit/881831e07e67390d84dda7662d59590078a48235))
* **ES:** Global y por-juego ahora funcionan igual en todas partes. Potencia (TDP, auto-TDP, frecuencia de GPU, modo de boost), Ventiladores, Pantalla (color, calibración, HDR) y CPU (SMT, boost, núcleos activos) tienen su selector Global / juego, y los mandos se remapean por juego en InputPlumber. Eliges Global y el juego en marcha sigue tu perfil global; eliges el juego y usa el suyo, y cambiar de uno a otro nunca borra ninguno. Un nuevo panel "Perfiles por juego" en Ajustes muestra lo que has configurado en cada juego, sección por sección, y te deja restablecer uno a global. Los juegos que no son de Steam conservan su perfil entre relanzamientos. Es una versión grande que tocó todas las secciones, así que si algo que antes funcionaba ahora va raro, repórtalo desde Ajustes. ([#175](https://github.com/Hooandee/panel-de-control/issues/175)) ([881831e](https://github.com/Hooandee/panel-de-control/commit/881831e07e67390d84dda7662d59590078a48235))

## [0.17.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.16.1...panel-de-control-v0.17.0) (2026-07-14)


### Features / Novedades

* On the original Legion Go the power section now offers the firmware performance modes (Quiet, Balanced, Performance) as presets under the arc. Picking one hands power, fan and LED to the firmware, and the plugin no longer forces the custom profile on every change, so a mode you set stops flipping back to turbo on its own. The fan section says clearly when a mode is running the fan, and the fan monitor now reads the speed straight from the controller on kernels whose driver doesn't publish it, so it shows up instead of looking undetected. ([#187](https://github.com/Hooandee/panel-de-control/issues/187)) ([e7a9a6d](https://github.com/Hooandee/panel-de-control/commit/e7a9a6dc19d1f0d31e38640c120f28c331e94d47))
* **ES:** En la Legion Go original la sección de potencia ahora ofrece los modos de rendimiento del firmware (Silencioso, Equilibrado, Rendimiento) como presets debajo del arco. Al elegir uno, el firmware pasa a llevar la potencia, el ventilador y el LED, y el plugin ya no fuerza el perfil personalizado en cada cambio, así que el modo que pongas deja de saltar solo a turbo. La sección de ventiladores dice con claridad cuándo es un modo el que lleva el ventilador, y el monitor ahora lee la velocidad directamente del controlador en los kernels cuyo driver no la publica, así aparece en vez de salir como no detectada. ([#187](https://github.com/Hooandee/panel-de-control/issues/187)) ([e7a9a6d](https://github.com/Hooandee/panel-de-control/commit/e7a9a6dc19d1f0d31e38640c120f28c331e94d47))

## [0.16.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.16.0...panel-de-control-v0.16.1) (2026-07-13)


### Bug Fixes / Correcciones

* Panel color (and HDR) now comes back on its own after a reboot or a full power-cycle. It was getting lost because the look is loaded into gamescope, which drops it while the session is still starting up, so the plugin now keeps re-applying it during startup until it sticks. ([#183](https://github.com/Hooandee/panel-de-control/issues/183)) ([a523a78](https://github.com/Hooandee/panel-de-control/commit/a523a7863fde7e60560b27628623ef3f891a1291))
* **ES:** El color del panel (y el HDR) ahora vuelve solo tras reiniciar o apagar y encender. Se perdía porque el look se carga en gamescope, que lo descarta mientras la sesión todavía arranca, así que el plugin ahora lo reaplica durante el arranque hasta que queda fijo. ([#183](https://github.com/Hooandee/panel-de-control/issues/183)) ([a523a78](https://github.com/Hooandee/panel-de-control/commit/a523a7863fde7e60560b27628623ef3f891a1291))

## [0.16.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.15.0...panel-de-control-v0.16.0) (2026-07-13)


### Features / Novedades

* Power boost is now a choice, not a hidden extra. A new Boost control picks how the SPPT and FPPT limits behave: Stable (what you set is what it draws, and the new default), Auto (a managed boost margin) or Custom (set the margins by hand). Existing setups move to Stable, so at the same TDP the handheld stops pulling more than you asked for. Some machines' firmware keeps a minimum, so the panel always shows the resulting limits. ([#176](https://github.com/Hooandee/panel-de-control/issues/176)) ([1f43847](https://github.com/Hooandee/panel-de-control/commit/1f43847f9e1491a1c2f25a39d74ba2f1556ab7c7))
* **ES:** El boost de potencia ahora se elige, ya no es un extra oculto. Un nuevo control de Boost decide cómo se comportan los límites SPPT y FPPT: Estable (lo que fijas es lo que gasta, y el nuevo modo por defecto), Auto (un margen de boost gestionado) o Personalizado (fijas los márgenes a mano). Los perfiles existentes pasan a Estable, así al mismo TDP el equipo deja de tirar más de lo que le pediste. El firmware de algunas máquinas mantiene un mínimo, por eso el panel siempre muestra los límites resultantes. ([#176](https://github.com/Hooandee/panel-de-control/issues/176)) ([1f43847](https://github.com/Hooandee/panel-de-control/commit/1f43847f9e1491a1c2f25a39d74ba2f1556ab7c7))

## [0.15.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.14.0...panel-de-control-v0.15.0) (2026-07-12)


### Features / Novedades

* The Display tab becomes a small color lab: one-tap looks (Native, Cinema, Vivid, Comfort) tuned per panel, an advanced mode with gamma, hue, black level, vibrance and manual RGB white balance on top of saturation and temperature/contrast, a night mode that warms the screen always or on the schedule you choose, and an HDR on/off toggle on the HDR-capable OLED panels (Steam Deck OLED, Legion Go 2). ([#168](https://github.com/Hooandee/panel-de-control/issues/168)) ([e1e5c4d](https://github.com/Hooandee/panel-de-control/commit/e1e5c4d6323561d1e47a29c7ffb1c3d92b003659))
* **ES:** La pestaña Pantalla se convierte en un pequeño laboratorio de color: ambientes de un toque (Nativo, Cine, Vivo, Cómodo) afinados por panel, un modo avanzado con gamma, tono, nivel de negro, vivacidad y balance manual de blancos (RGB) sobre la saturación y la temperatura/contraste, un modo nocturno que calienta la pantalla siempre o en el horario que elijas, y un interruptor de HDR en los paneles OLED con HDR (Steam Deck OLED, Legion Go 2). ([#168](https://github.com/Hooandee/panel-de-control/issues/168)) ([e1e5c4d](https://github.com/Hooandee/panel-de-control/commit/e1e5c4d6323561d1e47a29c7ffb1c3d92b003659))

## [0.14.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.13.0...panel-de-control-v0.14.0) (2026-07-11)


### Features / Novedades

* Adds support for five more handhelds, all experimental: the Legion Go 2 with the plain Ryzen Z2, the ROG Xbox Ally with the Ryzen Z2 A (whose bogus 100 W firmware ceiling is now capped to the safe 20 W it really runs at), the OneXPlayer F1 Pro, the GPD Win 5 and the GPD Win Max 2. Each gets a safe TDP ceiling and its own presets instead of landing on the 15 W generic profile. The GPD Win 5 also gets an opt-in "external cooler attached" toggle that raises its ceiling to 75 W once you confirm the cooler is on. ([#159](https://github.com/Hooandee/panel-de-control/issues/159)) ([ac56e21](https://github.com/Hooandee/panel-de-control/commit/ac56e212962d521580127a4a4138ec59b243aa98))
* **ES:** Añade soporte para cinco máquinas más, todas experimentales: la Legion Go 2 con el Ryzen Z2 normal, la ROG Xbox Ally con el Ryzen Z2 A (cuyo tope de firmware falso de 100 W queda capado a los 20 W seguros que de verdad usa), la OneXPlayer F1 Pro, la GPD Win 5 y la GPD Win Max 2. Cada una con su techo de TDP seguro y sus presets en vez de caer en el perfil genérico de 15 W. La GPD Win 5 además trae un interruptor opcional de "cooler externo puesto" que sube su techo a 75 W cuando confirmas que el cooler está conectado. ([#159](https://github.com/Hooandee/panel-de-control/issues/159)) ([ac56e21](https://github.com/Hooandee/panel-de-control/commit/ac56e212962d521580127a4a4138ec59b243aa98))

## [0.13.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.12.0...panel-de-control-v0.13.0) (2026-07-11)


### Features / Novedades

* Fan curves on the original Legion Go: the fan section turns into a drag-to-set curve editor, with presets and per-game curves, on the kernels that ship the Legion fan driver. Where the driver isn't there yet it stays a read-only RPM monitor and turns on by itself once the kernel includes it. ([#158](https://github.com/Hooandee/panel-de-control/issues/158)) ([342b585](https://github.com/Hooandee/panel-de-control/commit/342b5855e4c7d9fa1715b8ab6d666064ac13d895))
* **ES:** Curvas de ventilador en la Legion Go original: la sección de ventiladores pasa a un editor de curvas que arrastras con el dedo, con presets y curvas por juego, en los kernels que traen el driver de ventilador de la Legion. Donde el driver aún no está, se queda en monitor de RPM de solo lectura y se enciende solo en cuanto el kernel lo incluye. ([#158](https://github.com/Hooandee/panel-de-control/issues/158)) ([342b585](https://github.com/Hooandee/panel-de-control/commit/342b5855e4c7d9fa1715b8ab6d666064ac13d895))

## [0.12.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.11.0...panel-de-control-v0.12.0) (2026-07-11)


### Features / Novedades

* Adds support for the GPD Win Mini 2025 (Ryzen AI 9 HX 370/365) and the MSI Claw A8 (Ryzen Z2 Extreme). They're now recognised by name instead of landing on the generic profile, so their TDP can reach a safe 35 W instead of being capped at 15 W, each with tuned quick presets. Battery, CPU, colour, GPU clock and the fan monitor come along too. Experimental until it's confirmed on the devices. ([#153](https://github.com/Hooandee/panel-de-control/issues/153)) ([3dedcd7](https://github.com/Hooandee/panel-de-control/commit/3dedcd70fe51970603a545d20e2afaa07c4ad805))
* **ES:** Añade soporte para la GPD Win Mini 2025 (Ryzen AI 9 HX 370/365) y la MSI Claw A8 (Ryzen Z2 Extreme). Ahora se reconocen por su nombre en vez de caer en el perfil genérico, así su TDP llega a unos 35 W seguros en lugar de quedarse capado a 15 W, cada una con sus presets rápidos afinados. También llegan la batería, la CPU, el color, la frecuencia de GPU y el monitor de ventiladores. Experimental hasta confirmarlo en los equipos. ([#153](https://github.com/Hooandee/panel-de-control/issues/153)) ([3dedcd7](https://github.com/Hooandee/panel-de-control/commit/3dedcd70fe51970603a545d20e2afaa07c4ad805))

## [0.11.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.10.0...panel-de-control-v0.11.0) (2026-07-10)


### Features / Novedades

* Adds support for the AOKZOE A1X handheld (Ryzen AI 9 HX 370). It's now recognised by name instead of landing on the generic profile, so its TDP can reach the real 30 W instead of being capped at 15 W, with quick presets at 12 / 18 / 30 W. Experimental until it's confirmed on the device. ([#130](https://github.com/Hooandee/panel-de-control/issues/130)) ([5bb4882](https://github.com/Hooandee/panel-de-control/commit/5bb488236925fe7e00a0d812b228ccd47175db58))
* **ES:** Añade soporte para el handheld AOKZOE A1X (Ryzen AI 9 HX 370). Ahora se reconoce por su nombre en vez de caer en el perfil genérico, así su TDP llega a los 30 W reales en lugar de quedarse capado a 15 W, con presets rápidos a 12 / 18 / 30 W. Experimental hasta confirmarlo en el equipo. ([#130](https://github.com/Hooandee/panel-de-control/issues/130)) ([5bb4882](https://github.com/Hooandee/panel-de-control/commit/5bb488236925fe7e00a0d812b228ccd47175db58))

## [0.10.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.9.0...panel-de-control-v0.10.0) (2026-07-09)


### Features / Novedades

* The Power tab now shows the TDP the firmware is actually holding, not just the value you set, so download mode and changes made from other tools show up. Adds curated quick presets on the ROG Ally X and Xbox Ally X (with the active one highlighted), dims the screen right away in download mode, and ignores a bogus firmware TDP ceiling so the slider can never offer a dangerous value. ([#119](https://github.com/Hooandee/panel-de-control/issues/119)) ([cbc8e0e](https://github.com/Hooandee/panel-de-control/commit/cbc8e0ed33de5b489879c3cfce8c0e6491f8261a))
* **ES:** La pestaña de Potencia ahora muestra el TDP que el firmware tiene puesto de verdad, no solo el que fijaste tú, así se reflejan el modo descarga y los cambios hechos desde otras herramientas. Añade presets rápidos a medida en la ROG Ally X y la Xbox Ally X (con el activo resaltado), atenúa la pantalla al instante en modo descarga, e ignora un tope de TDP erróneo del firmware para que el slider nunca ofrezca un valor peligroso. ([#119](https://github.com/Hooandee/panel-de-control/issues/119)) ([cbc8e0e](https://github.com/Hooandee/panel-de-control/commit/cbc8e0ed33de5b489879c3cfce8c0e6491f8261a))

## [0.9.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.8.4...panel-de-control-v0.9.0) (2026-07-09)


### Features / Novedades

* Fan control on the Legion Go S: you can now set a fan curve on the Go S through a new experimental, opt-in mode. It's off by default, drives the fan over an unofficial path, and keeps a safety speed cap. ([#112](https://github.com/Hooandee/panel-de-control/issues/112)) ([2281a33](https://github.com/Hooandee/panel-de-control/commit/2281a33c127fe98b2eb9298725b4fe6b0f4c3a1b))
* **ES:** Control de ventilador en la Legion Go S: ya puedes poner una curva de ventilador en la Go S con un modo experimental y opcional. Viene desactivado, controla el ventilador por una vía no oficial y mantiene un tope de velocidad de seguridad. ([#112](https://github.com/Hooandee/panel-de-control/issues/112)) ([2281a33](https://github.com/Hooandee/panel-de-control/commit/2281a33c127fe98b2eb9298725b4fe6b0f4c3a1b))

## [0.8.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.8.3...panel-de-control-v0.8.4) (2026-07-08)


### Bug Fixes

* persist language and UI preferences across reboot ([#98](https://github.com/Hooandee/panel-de-control/issues/98)) ([0feb60e](https://github.com/Hooandee/panel-de-control/commit/0feb60e62e3a0a8c64443a9bd2fd811c6725b1a7))

## [0.8.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.8.2...panel-de-control-v0.8.3) (2026-07-08)


### Bug Fixes / Correcciones

* Download mode no longer fights your screen brightness: it keeps the level you set, the flicker to dark is gone, and it dims smoothly when you leave the device alone. ([#95](https://github.com/Hooandee/panel-de-control/issues/95)) ([31daef5](https://github.com/Hooandee/panel-de-control/commit/31daef590cd6bbc75a8186bb1f9d76468ae08d74))
* **ES:** El Modo Descarga ya no se pelea con el brillo de la pantalla: respeta el nivel que pongas, se acabaron los parpadeos a oscuro y atenúa de forma suave cuando dejas el equipo quieto. ([#95](https://github.com/Hooandee/panel-de-control/issues/95)) ([31daef5](https://github.com/Hooandee/panel-de-control/commit/31daef590cd6bbc75a8186bb1f9d76468ae08d74))

## [0.8.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.8.1...panel-de-control-v0.8.2) (2026-07-08)


### Features / Novedades

* Improved the problem report: it now includes the controller manager's log, so controller issues (like the rear buttons after waking from sleep) can be diagnosed without needing the device in hand. ([#93](https://github.com/Hooandee/panel-de-control/issues/93)) ([5d3fe99](https://github.com/Hooandee/panel-de-control/commit/5d3fe9985828297dc54aa3134469f54c4469fa47))
* **ES:** Mejorado el reporte de problemas: ahora incluye el registro del gestor de mandos, así los problemas de mando (como los botones traseros al salir de suspensión) se pueden diagnosticar sin tener el equipo delante. ([#93](https://github.com/Hooandee/panel-de-control/issues/93)) ([5d3fe99](https://github.com/Hooandee/panel-de-control/commit/5d3fe9985828297dc54aa3134469f54c4469fa47))


### Miscellaneous Chores

* release panel-de-control 0.8.2 ([bc89561](https://github.com/Hooandee/panel-de-control/commit/bc895615dccf63b3bccbbbf65eaf523044605bd4))

## [0.8.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.8.0...panel-de-control-v0.8.1) (2026-07-07)


### Bug Fixes / Correcciones

* Reporting a problem now needs a short description before you can send it, so I actually know what went wrong. On the Legion Go the fan monitor now shows a single real fan instead of a phantom second one stuck at 0. ([#81](https://github.com/Hooandee/panel-de-control/issues/81)) ([a4be837](https://github.com/Hooandee/panel-de-control/commit/a4be83700d79108b376d58b27aa006a4f7c60eb5))
* **ES:** Reportar un problema ahora pide una breve descripción antes de poder enviarlo, así sé de verdad qué falló. En la Legion Go el monitor de ventiladores ahora muestra un solo ventilador real en vez de un segundo fantasma clavado en 0. ([#81](https://github.com/Hooandee/panel-de-control/issues/81)) ([a4be837](https://github.com/Hooandee/panel-de-control/commit/a4be83700d79108b376d58b27aa006a4f7c60eb5))

## [0.8.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.7.0...panel-de-control-v0.8.0) (2026-07-07)


### Features / Novedades

* The OneXPlayer OneXFly Apex is now recognised by name instead of showing up as a generic device, and it gets working TDP control through the generic AMD path. Fans and the charge limit stay off until they can be confirmed on the hardware, so the device is marked experimental for now. Bug reports also gather more device detail, which makes it easier to add support for new handhelds like this one. ([#78](https://github.com/Hooandee/panel-de-control/issues/78)) ([e407d17](https://github.com/Hooandee/panel-de-control/commit/e407d17b74a70f35669dbaf12241111c3e3bf6e7))
* **ES:** La OneXPlayer OneXFly Apex ahora se reconoce por su nombre en lugar de aparecer como dispositivo genérico, y obtiene control de TDP por la vía genérica de AMD. Los ventiladores y el límite de carga quedan desactivados hasta poder confirmarlos en el equipo, así que de momento va marcada como experimental. Los reportes de problemas también recogen más detalle del dispositivo, lo que facilita dar soporte a equipos nuevos como este. ([#78](https://github.com/Hooandee/panel-de-control/issues/78)) ([e407d17](https://github.com/Hooandee/panel-de-control/commit/e407d17b74a70f35669dbaf12241111c3e3bf6e7))

## [0.7.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.6.0...panel-de-control-v0.7.0) (2026-07-07)


### Features / Novedades

* The volume and brightness buttons can now show the exact value on screen without opening the panel: turn on "Show value when changing volume or brightness" under Ajustes and a small toast shows the number as you adjust, speaker/sun icon, silent, and off by default. ([#73](https://github.com/Hooandee/panel-de-control/issues/73)) ([27bb34a](https://github.com/Hooandee/panel-de-control/commit/27bb34adba25d0949493d9c236d4e1380786d1cb))
* **ES:** Los botones de volumen y brillo ahora pueden mostrar el valor exacto en pantalla sin abrir el panel: activa «Mostrar valor al cambiar volumen o brillo» en Ajustes y un pequeño aviso muestra el número mientras ajustas, con icono de altavoz/sol, silencioso y desactivado por defecto. ([#73](https://github.com/Hooandee/panel-de-control/issues/73)) ([27bb34a](https://github.com/Hooandee/panel-de-control/commit/27bb34adba25d0949493d9c236d4e1380786d1cb))

## [0.6.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.5.0...panel-de-control-v0.6.0) (2026-07-06)


### Features / Novedades

* You can now hide the battery health info (health, charge cycles and capacity) from the Battery card, with a single toggle under Ajustes → Personalizar, for anyone who'd rather not keep an eye on it. You can also move between tabs with the L1/R1 shoulder buttons. ([#51](https://github.com/Hooandee/panel-de-control/issues/51)) ([bbba2ed](https://github.com/Hooandee/panel-de-control/commit/bbba2ed325b863c94cb75b09513af28c1b4610d2))
* **ES:** Ahora puedes ocultar la información de salud de la batería (salud, ciclos de carga y capacidad) de la tarjeta de Batería, con un solo interruptor en Ajustes → Personalizar, para quien prefiera no estar pendiente de ella. Además puedes cambiar de pestaña con los gatillos L1/R1. ([#51](https://github.com/Hooandee/panel-de-control/issues/51)) ([bbba2ed](https://github.com/Hooandee/panel-de-control/commit/bbba2ed325b863c94cb75b09513af28c1b4610d2))

## [0.5.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.4.2...panel-de-control-v0.5.0) (2026-07-06)


### Features / Novedades

* MSI Claw: the Ventiladores tab now shows the fan curve your Claw's firmware applies, read-only, with the live temperature marker, so you can see how it behaves even though its driver doesn't let apps edit the curve yet. The fan RPM monitor also shows both fans correctly. Editable, safe fan-speed control for the Claw is in progress. ([#42](https://github.com/Hooandee/panel-de-control/issues/42)) ([414fca1](https://github.com/Hooandee/panel-de-control/commit/414fca15c6f7e9cd5f305e7a38aa3d29d4d6f246))
* **ES:** MSI Claw: la pestaña Ventiladores ahora muestra la curva de ventilación que aplica el firmware de tu Claw, en solo lectura, con la marca de temperatura en vivo, así ves cómo se comporta aunque su driver todavía no deje a las apps editar la curva. El monitor de RPM también muestra bien los dos ventiladores. El control editable y seguro de la velocidad del ventilador para el Claw está en desarrollo. ([#42](https://github.com/Hooandee/panel-de-control/issues/42)) ([414fca1](https://github.com/Hooandee/panel-de-control/commit/414fca15c6f7e9cd5f305e7a38aa3d29d4d6f246))

## [0.4.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.4.1...panel-de-control-v0.4.2) (2026-07-06)


### Performance Improvements / Mejoras de rendimiento

* The control panel and its live readouts stay responsive even when a system tool (the display compositor, the fan service) is slow to answer, the heavy work now runs in the background instead of briefly freezing the panel. ([#40](https://github.com/Hooandee/panel-de-control/issues/40)) ([c404201](https://github.com/Hooandee/panel-de-control/commit/c4042011f88502ef2afaabbc094a07a312a1f51a))
* **ES:** El panel y sus lecturas en vivo siguen respondiendo aunque una herramienta del sistema (el compositor de pantalla, el servicio de ventiladores) tarde en contestar, el trabajo pesado ahora corre en segundo plano en vez de congelar el panel un instante. ([#40](https://github.com/Hooandee/panel-de-control/issues/40)) ([c404201](https://github.com/Hooandee/panel-de-control/commit/c4042011f88502ef2afaabbc094a07a312a1f51a))

## [0.4.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.4.0...panel-de-control-v0.4.1) (2026-07-05)


### Bug Fixes / Correcciones

* Keep panel color working when gamescope's socket appears after load: the Pantalla (display color) tab no longer vanishes when the plugin starts before gamescope is ready, detection now recovers on its own instead of staying off for the whole session. ([d3fd9d2](https://github.com/Hooandee/panel-de-control/commit/d3fd9d22d8165793c5d0f695148e339b44d92ef4))
* **ES:** El control de color sigue funcionando cuando el socket de gamescope aparece tras el arranque: la pestaña Pantalla ya no desaparece si el plugin arranca antes de que gamescope esté listo, la detección se recupera sola en vez de quedarse desactivada toda la sesión. ([d3fd9d2](https://github.com/Hooandee/panel-de-control/commit/d3fd9d22d8165793c5d0f695148e339b44d92ef4))

## [0.4.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.3.0...panel-de-control-v0.4.0) (2026-07-05)


### Features

* author channel link in Settings ([00490fc](https://github.com/Hooandee/panel-de-control/commit/00490fc856509fe24c060de95a46068f689909ac))
* author channel link in Settings ([55ab769](https://github.com/Hooandee/panel-de-control/commit/55ab769e6eca046279e0c440d912a41ad875ee4d))

## [0.3.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.2.4...panel-de-control-v0.3.0) (2026-07-04)


### Features

* capability-probe fallbacks for unrecognised handhelds ([0515652](https://github.com/Hooandee/panel-de-control/commit/051565214091b6ce8fe0731548b80f715c27f4f8))
* capability-probe fallbacks for unrecognised handhelds ([87053e6](https://github.com/Hooandee/panel-de-control/commit/87053e609f8bb438e3e85cf2d54bf2582a2d50d3))
* control-center UI polish, Steam Deck fan control, Legion Go S refinements ([#14](https://github.com/Hooandee/panel-de-control/issues/14)) ([9958268](https://github.com/Hooandee/panel-de-control/commit/99582683e92fe15fcc193316de9401d42b980c95))
* controller manager hub with per-device remap (Mandos) ([cc6e5b8](https://github.com/Hooandee/panel-de-control/commit/cc6e5b8a06e025fe06c7b18e754cd2bf7f53ffb3))
* display color calibration, active CPU cores, and GPU clock controls ([30eec65](https://github.com/Hooandee/panel-de-control/commit/30eec652381d80ae0c26b7cc02c59f5a190153cb))
* in-plugin problem reporter ([1752878](https://github.com/Hooandee/panel-de-control/commit/1752878a0c3b73c9f44bf34892e88ee574fce4de))
* in-plugin problem reporter ([59afbd7](https://github.com/Hooandee/panel-de-control/commit/59afbd7db71fc7b48c5bd874c6f8133d889287b1))
* Legion Go S support (detection, fan monitor, fan modes) ([2bed969](https://github.com/Hooandee/panel-de-control/commit/2bed969e2da300f092f3156b4ea5bb56afc98702))
* plain-language glossary of handheld terms in Settings ([9a95918](https://github.com/Hooandee/panel-de-control/commit/9a959180eb000c0fd1df396b7bdddd4d00139768))
* RGB lighting card, open or install Colores from Sistema ([5e96f91](https://github.com/Hooandee/panel-de-control/commit/5e96f91a0ad3b75e43e5a17b0243925235cdf789))


### Bug Fixes

* spawn modprobe (MSI) and gamescopectl (color) via clean_env + absolute path ([#15](https://github.com/Hooandee/panel-de-control/issues/15)) ([160611f](https://github.com/Hooandee/panel-de-control/commit/160611fa195948d99243c27ad50505ff653d5da9))

## [0.2.4](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.2.3...panel-de-control-v0.2.4) (2026-07-02)


### Bug Fixes

* minor fixes ([78ab7bd](https://github.com/Hooandee/panel-de-control/commit/78ab7bd69fb26db2f6bad429a84e08b3849168f1))

## [0.2.3](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.2.2...panel-de-control-v0.2.3) (2026-07-02)


### Bug Fixes

* minor fixes ([0cd1723](https://github.com/Hooandee/panel-de-control/commit/0cd1723f7fec8c33a328f5a74cdfcddb5a05ae2e))

## [0.2.2](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.2.1...panel-de-control-v0.2.2) (2026-07-02)


### Bug Fixes

* show the changelog in a formatted modal instead of raw inline text ([c7a7b8f](https://github.com/Hooandee/panel-de-control/commit/c7a7b8f4ef5c96b4a11f40b990c0b60bc448c15e))

## [0.2.1](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.2.0...panel-de-control-v0.2.1) (2026-07-02)


### Bug Fixes

* match GitHub's dotted release asset name ([3d71531](https://github.com/Hooandee/panel-de-control/commit/3d71531b2d2a5f279b7da7916f98f80db0bea55b))

## [0.2.0](https://github.com/Hooandee/panel-de-control/compare/panel-de-control-v0.1.0...panel-de-control-v0.2.0) (2026-07-02)


### Features

* add advanced boost controls to the Potencia panel ([0b6bf88](https://github.com/Hooandee/panel-de-control/commit/0b6bf88f6a873784fc36b3a2d233cee6723b84d8))
* add advanced TDP level types and bridges to api ([bafa2d4](https://github.com/Hooandee/panel-de-control/commit/bafa2d491767e1f90b3b1933dc2f77891ce285f8))
* add asus fan-curve control backend with safe sanitisation ([295f65a](https://github.com/Hooandee/panel-de-control/commit/295f65afb1542454d45dcb07c2b11ebbd5000323))
* add control-center shell with tabbed sections ([0c5a768](https://github.com/Hooandee/panel-de-control/commit/0c5a768711902acb256889f0f3b63c73697e08fb))
* add device detection with per-device profiles and generic fallback ([5a3ef4c](https://github.com/Hooandee/panel-de-control/commit/5a3ef4cae77935613d167d270e0cd2c3d487b494))
* add firmware-attributes TDP backend (ASUS/Lenovo/MSI) ([862461d](https://github.com/Hooandee/panel-de-control/commit/862461da04541a174d8c90b88cd27f32e71b8264))
* add FPS-target auto-TDP control loop and RPCs ([365ff41](https://github.com/Hooandee/panel-de-control/commit/365ff4161446396a50c6b728a2a678027c02308b))
* add FPS-target selector and live FPS gauge ([8fe8205](https://github.com/Hooandee/panel-de-control/commit/8fe8205843756e2b653d78d7fb4a2227f890a482))
* add in-plugin self-updater ([22ff447](https://github.com/Hooandee/panel-de-control/commit/22ff44752ad943214bc355011fdd9f342601b19f))
* add PdC UI theme, device header and language toggle ([c973ab3](https://github.com/Hooandee/panel-de-control/commit/c973ab3ceed420b60fc653e24c0260f8faf5263c))
* add per-device TDP backend factory with graceful fallback ([9a9bcf9](https://github.com/Hooandee/panel-de-control/commit/9a9bcf9dad45f4b5e6028d17000a3ebabbb77e7b))
* add per-PL limits and explicit level control to TDP backends ([f380339](https://github.com/Hooandee/panel-de-control/commit/f3803391ba09f503e78e3ca68d04bf0c60b3c0d0))
* add power-arc TDP gauge component ([917e4f1](https://github.com/Hooandee/panel-de-control/commit/917e4f131311bfabc6ec713fd9f91805c4abb8e0))
* add pure helpers for boost margin math ([23a1ec4](https://github.com/Hooandee/panel-de-control/commit/23a1ec4e40f3a176ecddd96fc7ea0399c2c7e7e1))
* add pure TDP view logic (zones, arc color, angle) ([c838005](https://github.com/Hooandee/panel-de-control/commit/c83800525b6ccc376bfd06232dedaca663d5de6a))
* add read-only fan monitor (Ventiladores section) ([4209b3f](https://github.com/Hooandee/panel-de-control/commit/4209b3f5ab6c727961969102082f0ad7219d99d4))
* add running-game detection hook for per-game TDP ([a94731f](https://github.com/Hooandee/panel-de-control/commit/a94731fe5092d01bfb6cf546607ca4a8744a84ba))
* add ryzenadj generic AMD fallback TDP backend ([2a291ab](https://github.com/Hooandee/panel-de-control/commit/2a291ab8f7e35d1ff8e8ab12ddbc7d6744b73078))
* add Spanish-first i18n with English fallback ([dae76f7](https://github.com/Hooandee/panel-de-control/commit/dae76f7d838d7413a61bc5e12ce70ceb4b831d3e))
* add Steam Deck hwmon power-cap TDP backend ([5f35477](https://github.com/Hooandee/panel-de-control/commit/5f354772301999ff894d82dc4a46d6e1cb39d549))
* add TDP lifecycle re-apply on resume and AC/DC transitions ([75442a6](https://github.com/Hooandee/panel-de-control/commit/75442a619ed414d3feec9fda5ad5aee06c27144b))
* add TDP profile selector and presets ([b23fec2](https://github.com/Hooandee/panel-de-control/commit/b23fec240fd2b2f043bde6f80e333141c3543517))
* add TDP ProfileStore with per-game inheritance ([23d193a](https://github.com/Hooandee/panel-de-control/commit/23d193a7a37577166693307ed85f8c2a09a38bab))
* add TDP RPC bridges and types to api.ts ([3e57de3](https://github.com/Hooandee/panel-de-control/commit/3e57de3f43f8881349fd1ef0def632d411e1207e))
* add TDP value types (TdpLimits, TdpResult) ([9e07983](https://github.com/Hooandee/panel-de-control/commit/9e07983ad01d59dbf1b0adf43e71b0767d51cf8a))
* add TDPBackend interface and NullBackend ([9004015](https://github.com/Hooandee/panel-de-control/commit/900401516a35ac780d30cbb0b1a13b8d05d42ac5))
* add usage telemetry store and sampler ([d609dd8](https://github.com/Hooandee/panel-de-control/commit/d609dd8b4d4e1caeb2e59d2190083ca7ccabd39a))
* advanced TDP, auto-TDP, battery ceiling, telemetry and fan-curve control ([b7ca38d](https://github.com/Hooandee/panel-de-control/commit/b7ca38d50a1b5a2e390be43d87c5c35727590578))
* assistive auto-adaptation, GPU-driven auto-TDP, adaptive fan mode, learning ([3bd6488](https://github.com/Hooandee/panel-de-control/commit/3bd64889349b174f67741c909fd0d8d2f8bd95c8))
* assistive fan-curve suggestions + multi-device fan & TDP control ([74bf87e](https://github.com/Hooandee/panel-de-control/commit/74bf87ebf05196732ac47144931d9794e94c6a18))
* assistive fan-curve suggestions + multi-device fan & TDP control ([44f5d12](https://github.com/Hooandee/panel-de-control/commit/44f5d12c39238fb64eea1b18313b4bf2ca98bb80))
* cap TDP to a device-aware battery ceiling on DC power ([38516c2](https://github.com/Hooandee/panel-de-control/commit/38516c23556afa03396d0daa77601c3a4a9ae001))
* customizable tab and block layout ([03f5cea](https://github.com/Hooandee/panel-de-control/commit/03f5cea757f9b49f07d724e40f6a181a860f2252))
* expose advanced PL levels and reset over TDP RPC ([87264ae](https://github.com/Hooandee/panel-de-control/commit/87264aeb34c46e9205a6778fa116f7e2d4f8785d))
* expose detected device profile via get_device RPC ([7cf5621](https://github.com/Hooandee/panel-de-control/commit/7cf5621f8aa9ab96735d9223893eb6f91d47e2d9))
* expose fan-curve RPCs and restore-auto fail-safe on unload ([9043bf9](https://github.com/Hooandee/panel-de-control/commit/9043bf9a7513428f65c9afd79faf2471b10f6d5c))
* expose global_watts in TDP state for accurate scope display ([8ae72a2](https://github.com/Hooandee/panel-de-control/commit/8ae72a29bae7411abf7b4d385027166938db27c1))
* expose TDP RPCs and wire lifecycle manager ([223feaf](https://github.com/Hooandee/panel-de-control/commit/223feaf232140a0d9e3f08dfcdb0d65dc9519e25))
* fan-curve editor, sensor dashboard, and usage-telemetry opt-out ([d8d39b4](https://github.com/Hooandee/panel-de-control/commit/d8d39b4f640fbdfc731c2443adb76aca9a04056f))
* fan-curve editor, sensor dashboard, and usage-telemetry opt-out ([7a3fb9c](https://github.com/Hooandee/panel-de-control/commit/7a3fb9cd742c81eb929db3f0107db7f3ecdf5a9b))
* live auto-TDP gauge and ceiling note in the power panel ([87eb7c2](https://github.com/Hooandee/panel-de-control/commit/87eb7c263924ff1cbefa6fd6dfd909399d50713a))
* move language flags below device header with spacing ([7a3f97c](https://github.com/Hooandee/panel-de-control/commit/7a3f97c7e9f36411d28afa5ec83bfd1c6a913875))
* read actual APU power draw via hwmon ([123461f](https://github.com/Hooandee/panel-de-control/commit/123461f745c219c62394388ead206f91571dd5c7))
* read GPU load and add auto-TDP controller ([6fa88ec](https://github.com/Hooandee/panel-de-control/commit/6fa88ecb2cb751cf4e8bddea605b65839a181da6))
* read real game FPS from gamescope stats pipe ([3c7c486](https://github.com/Hooandee/panel-de-control/commit/3c7c486901149953f07a730aaef460419c94be43))
* render device header and language switch in the panel ([af3afb5](https://github.com/Hooandee/panel-de-control/commit/af3afb5d2a482a8e9fe9fcac54df64bd81414f99))
* replace emoji icons with Lucide (react-icons/lu) ([dccde53](https://github.com/Hooandee/panel-de-control/commit/dccde53f7ea2cf1e5c04bd46005b302223f590dd))
* sample telemetry in-game and expose get_telemetry RPC ([0331c8f](https://github.com/Hooandee/panel-de-control/commit/0331c8f84f455b638068adec99072928bf283e98))
* scaffold Panel de Control Decky plugin skeleton ([50ebdb8](https://github.com/Hooandee/panel-de-control/commit/50ebdb845b1ff6ac30c0a9590a568deabeaffaeb))
* store per-PL levels in TDP ProfileStore with migration ([61cd7bb](https://github.com/Hooandee/panel-de-control/commit/61cd7bb80d8edaabbdb7b5887e45846a882e67f1))
* store TDP boost as auto/manual margins with derivation ([a62d093](https://github.com/Hooandee/panel-de-control/commit/a62d093f0ad0e126b2c353032976c488a2fbb2b8))
* **system:** battery card with health, cycles and per-device charge limit ([08a3c07](https://github.com/Hooandee/panel-de-control/commit/08a3c07cd1be43bfb604f34043ea96c5034492f0))
* **system:** CPU controls (SMT + turbo boost) and collapsible cards ([4e1345c](https://github.com/Hooandee/panel-de-control/commit/4e1345cdeb5a530718df455b9a82475422af1951))
* **system:** download mode (low-power) with ambient screen dim ([52c68c0](https://github.com/Hooandee/panel-de-control/commit/52c68c07307cc9fdfe8005e7bc7f1d9f6655314a))
* **system:** persist collapsed state of cards per section ([b7bc1d4](https://github.com/Hooandee/panel-de-control/commit/b7bc1d431e5cb379162c215f0cff903131911b1d))
* use Colores-style flag language toggle instead of dropdown ([f21d321](https://github.com/Hooandee/panel-de-control/commit/f21d3210a023dee200bb4fbc1bd31c2d1168c49f))
* wire auto-TDP control loop and RPCs ([d8d3aab](https://github.com/Hooandee/panel-de-control/commit/d8d3aab4bcb80957598b020895dd7eb159b559a6))
* wire TDP power-arc section into the panel ([4dcacd5](https://github.com/Hooandee/panel-de-control/commit/4dcacd56f306d4097dbdf005e5b7cd353521e905))


### Bug Fixes

* average GPU busy over a short burst to fix noisy Deck readings ([0e44bc4](https://github.com/Hooandee/panel-de-control/commit/0e44bc4a95bc18c264ffb0655162b389db366ba3))
* average GPU busy over a short burst to fix noisy Steam Deck readings ([47cec1f](https://github.com/Hooandee/panel-de-control/commit/47cec1fa61455d029b967c8d5703709a2d1f7f4f))
* contain power sliders within their card and make boost math NaN-safe ([07efd45](https://github.com/Hooandee/panel-de-control/commit/07efd4503976e80ff82e4e81b464f545617ba872))
* **customize:** guard against a corrupt saved layout bricking the panel ([f90ea01](https://github.com/Hooandee/panel-de-control/commit/f90ea01e0d98176e63fed732a30cf54ae62ef70e))
* enforce auto/manual margin invariant on profile load ([382e538](https://github.com/Hooandee/panel-de-control/commit/382e538696d440792305f95b1228c06d0c81598b))
* harden TDP RPC against bad scope/appid, keep lifecycle poller alive, guard atomic save path ([6fdb2c6](https://github.com/Hooandee/panel-de-control/commit/6fdb2c69a103a60e3ce92aebd35269ab903e1fad))
* keep auto-reset UI consistent and hide unbounded boost rails ([7cab9b4](https://github.com/Hooandee/panel-de-control/commit/7cab9b4d89cc3cf7f30ceae7fbcd5f9064fbac90))
* make advanced boost sliders optimistic and independent ([1025ad7](https://github.com/Hooandee/panel-de-control/commit/1025ad717ca41003627ab7515fbd31cc5b159053))
* remove unused pytest import (ruff in CI lints tests/) ([e3afb5b](https://github.com/Hooandee/panel-de-control/commit/e3afb5b6c8006dbcb56c055c1626870052a7f89e))
* ruff lint failure on main (unused import in tests/) ([cd831dd](https://github.com/Hooandee/panel-de-control/commit/cd831dd2b2f03793384e0d2027ce64bc88063cda))
* **system:** drive volume to the output channel (audioType 1) ([a979d49](https://github.com/Hooandee/panel-de-control/commit/a979d49b4dd0a5a16b1598ddf99a7f2c137237e4))
* **system:** hide battery cycle count when the firmware reports a fake 0 ([e7c04f3](https://github.com/Hooandee/panel-de-control/commit/e7c04f30f7802cf0ebf94fd94623c23308b6a888))
* **system:** show the real CPU model and label max frequency honestly ([6d91471](https://github.com/Hooandee/panel-de-control/commit/6d9147103ec7092b7f46859804b97e60dc21e0b8))
* **system:** stop the brightness/volume slider jumping on stale echoes ([eadc141](https://github.com/Hooandee/panel-de-control/commit/eadc14168b665dc4a09e2560a6a599a8f3156b81))
* tighten control-center spacing, iconography and layout ([6dfebe2](https://github.com/Hooandee/panel-de-control/commit/6dfebe2115d275fd592d99f1193e1e4c7c12b905))


### Performance Improvements

* **customize:** memoize tab/block id resolution on the render path ([42dcbdb](https://github.com/Hooandee/panel-de-control/commit/42dcbdbc3c42af8d0083d5902d79906a3c757408))
