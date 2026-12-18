import type { Lang } from "../i18n";

interface UpdaterStrings {
  floating: {
    title: string;
    update: string;
    later: string;
  };
  panel: {
    version: string;
    latest: string;
    newPrefix: string;
    checking: string;
    check: string;
    update: string;
    error: string;
  };
  modal: {
    title: string;
    noNotes: string;
    install: string;
    installing: string;
    installed: string;
    restartNote: string;
    restart: string;
    restarting: string;
    failed: string;
  };
  availableTitle: string;
}

const STRINGS: Record<Lang, UpdaterStrings> = {
  es: {
    floating: { title: "Nueva versión disponible", update: "Actualizar", later: "Más tarde" },
    panel: {
      version: "Versión",
      latest: "(última)",
      newPrefix: "nueva",
      checking: "buscando…",
      check: "Buscar actualizaciones",
      update: "Ver novedades e instalar",
      error: "No se pudo comprobar. Revisa tu conexión.",
    },
    modal: {
      title: "Novedades",
      noNotes: "Sin notas para esta versión.",
      install: "Instalar actualización",
      installing: "Instalando…",
      installed: "Actualización instalada.",
      restartNote: "Reinicia Decky para aplicarla.",
      restart: "Reiniciar Decky",
      restarting: "Reiniciando Decky…",
      failed: "No se pudo instalar. Inténtalo de nuevo.",
    },
    availableTitle: "Actualización disponible",
  },
  en: {
    floating: { title: "New version available", update: "Update", later: "Later" },
    panel: {
      version: "Version",
      latest: "(latest)",
      newPrefix: "new",
      checking: "checking…",
      check: "Check for updates",
      update: "See what's new & install",
      error: "Couldn't check. Check your connection.",
    },
    modal: {
      title: "What's new",
      noNotes: "No notes for this release.",
      install: "Install update",
      installing: "Installing…",
      installed: "Update installed.",
      restartNote: "Restart Decky to apply it.",
      restart: "Restart Decky",
      restarting: "Restarting Decky…",
      failed: "Install failed. Please try again.",
    },
    availableTitle: "Update available",
  },
  it: {
    floating: { title: "Nuova versione disponibile", update: "Aggiorna", later: "Più tardi" },
    panel: {
      version: "Versione",
      latest: "(più recente)",
      newPrefix: "disponibile",
      checking: "verifica in corso…",
      check: "Cerca aggiornamenti",
      update: "Scopri le novità e installa",
      error: "Verifica non riuscita. Controlla la connessione.",
    },
    modal: {
      title: "Novità",
      noNotes: "Nessuna nota per questa versione.",
      install: "Installa l'aggiornamento",
      installing: "Installazione in corso…",
      installed: "Aggiornamento installato.",
      restartNote: "Riavvia Decky per applicare l'aggiornamento.",
      restart: "Riavvia Decky",
      restarting: "Riavvio di Decky…",
      failed: "Installazione non riuscita. Riprova.",
    },
    availableTitle: "Aggiornamento disponibile",
  },
  de: {
    floating: { title: "Neue Version verfügbar", update: "Aktualisieren", later: "Später" },
    panel: {
      version: "Version",
      latest: "(aktuell)",
      newPrefix: "neu",
      checking: "Suche läuft…",
      check: "Nach Updates suchen",
      update: "Neuigkeiten ansehen und installieren",
      error: "Die Suche ist fehlgeschlagen. Prüfe deine Verbindung.",
    },
    modal: {
      title: "Neuigkeiten",
      noNotes: "Für diese Version gibt es keine Hinweise.",
      install: "Update installieren",
      installing: "Installation läuft…",
      installed: "Update installiert.",
      restartNote: "Starte Decky neu, um das Update anzuwenden.",
      restart: "Decky neu starten",
      restarting: "Decky wird neu gestartet…",
      failed: "Die Installation ist fehlgeschlagen. Versuche es erneut.",
    },
    availableTitle: "Update verfügbar",
  },
  "pt-BR": {
    floating: { title: "Nova versão disponível", update: "Atualizar", later: "Mais tarde" },
    panel: {
      version: "Versão",
      latest: "(mais recente)",
      newPrefix: "nova",
      checking: "verificando…",
      check: "Verificar atualizações",
      update: "Ver novidades e instalar",
      error: "Não foi possível verificar. Confira sua conexão.",
    },
    modal: {
      title: "Novidades",
      noNotes: "Não há notas para esta versão.",
      install: "Instalar atualização",
      installing: "Instalando…",
      installed: "Atualização instalada.",
      restartNote: "Reinicie o Decky para aplicar a atualização.",
      restart: "Reiniciar o Decky",
      restarting: "Reiniciando o Decky…",
      failed: "Não foi possível instalar. Tente novamente.",
    },
    availableTitle: "Atualização disponível",
  },
  fr: {
    floating: { title: "Nouvelle version disponible", update: "Mettre à jour", later: "Plus tard" },
    panel: {
      version: "Version",
      latest: "(à jour)",
      newPrefix: "nouvelle",
      checking: "recherche…",
      check: "Rechercher des mises à jour",
      update: "Voir les nouveautés et installer",
      error: "La recherche a échoué. Vérifiez votre connexion.",
    },
    modal: {
      title: "Nouveautés",
      noNotes: "Aucune note pour cette version.",
      install: "Installer la mise à jour",
      installing: "Installation…",
      installed: "Mise à jour installée.",
      restartNote: "Redémarrez Decky pour appliquer la mise à jour.",
      restart: "Redémarrer Decky",
      restarting: "Redémarrage de Decky…",
      failed: "L'installation a échoué. Réessayez.",
    },
    availableTitle: "Mise à jour disponible",
  },
  ru: {
    floating: { title: "Доступна новая версия", update: "Обновить", later: "Позже" },
    panel: {
      version: "Версия",
      latest: "(последняя)",
      newPrefix: "новая",
      checking: "проверяем…",
      check: "Проверить обновления",
      update: "Что нового и установить",
      error: "Не удалось проверить. Проверь соединение.",
    },
    modal: {
      title: "Что нового",
      noNotes: "Для этой версии нет заметок.",
      install: "Установить обновление",
      installing: "Устанавливаем…",
      installed: "Обновление установлено.",
      restartNote: "Перезапусти Decky, чтобы применить.",
      restart: "Перезапустить Decky",
      failed: "Не удалось установить. Попробуй ещё раз.",
    },
    availableTitle: "Доступно обновление",
  },
};

export function getUpdaterStrings(lang: Lang): UpdaterStrings {
  return STRINGS[lang];
}
