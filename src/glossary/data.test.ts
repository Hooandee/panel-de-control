import { describe, it, expect } from "vitest";
import { CATEGORIES, pick, pickTerm, type GlossaryTerm } from "./data";

describe("glossary data", () => {
  const terms = CATEGORIES.flatMap((c) => c.terms);

  it("has categories, each with at least one term", () => {
    expect(CATEGORIES.length).toBeGreaterThan(0);
    for (const c of CATEGORIES) expect(c.terms.length).toBeGreaterThan(0);
  });

  it("uses unique category ids", () => {
    const ids = CATEGORIES.map((c) => c.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("uses unique term ids across the whole glossary", () => {
    const ids = terms.map((t) => t.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("uses unique term display names (no two cards titled the same)", () => {
    const names = terms.map((t) => t.term);
    expect(new Set(names).size).toBe(names.length);

    const italianNames = terms.map((t) => t.termIt);
    expect(italianNames.every(Boolean)).toBe(true);
    expect(new Set(italianNames).size).toBe(italianNames.length);

    const germanNames = terms.map((t) => t.termDe);
    expect(germanNames.every(Boolean)).toBe(true);
    expect(new Set(germanNames).size).toBe(germanNames.length);

    const brazilianPortugueseNames = terms.map((t) => t.termPtBR);
    expect(brazilianPortugueseNames.every(Boolean)).toBe(true);
    expect(new Set(brazilianPortugueseNames).size).toBe(brazilianPortugueseNames.length);

    const frenchNames = terms.map((t) => t.termFr);
    expect(frenchNames.every(Boolean)).toBe(true);
    expect(new Set(frenchNames).size).toBe(frenchNames.length);

    const chineseNames = terms.map((t) => t.termZhCN);
    expect(chineseNames.every(Boolean)).toBe(true);
    expect(new Set(chineseNames).size).toBe(chineseNames.length);
  });

  it("has non-empty text in every language for each category title", () => {
    for (const c of CATEGORIES) {
      expect(c.es.trim()).not.toBe("");
      expect(c.en.trim()).not.toBe("");
      expect(c.it.trim()).not.toBe("");
      expect(c.de.trim()).not.toBe("");
      expect(c.ptBR.trim()).not.toBe("");
      expect(c.fr.trim()).not.toBe("");
      expect(c.zhCN.trim()).not.toBe("");
    }
  });

  it("has a name and non-empty explanation in every language for each term", () => {
    for (const t of terms) {
      expect(t.term.trim()).not.toBe("");
      expect(t.es.trim()).not.toBe("");
      expect(t.en.trim()).not.toBe("");
      expect(t.it.trim()).not.toBe("");
      expect(t.de.trim()).not.toBe("");
      expect(t.ptBR.trim()).not.toBe("");
      expect(t.fr.trim()).not.toBe("");
      expect(t.termZhCN?.trim()).toBeTruthy();
      expect(t.zhCN?.trim()).toBeTruthy();
    }
  });

  it("does not use em dashes in Italian text", () => {
    const italian = CATEGORIES.flatMap((category) => [
      category.it,
      ...category.terms.flatMap((term) => [term.termIt, term.it]),
    ]);

    expect(italian.some((value) => value.includes("—"))).toBe(false);
  });

  it("uses Italian generated-frame terminology", () => {
    const frameGeneration = terms.find((term) => term.id === "frame-gen");

    expect(frameGeneration).toMatchObject({
      termIt: "Generazione di fotogrammi",
      it: "Il dispositivo calcola fotogrammi aggiuntivi e li inserisce tra quelli reali per rendere il movimento più fluido. Il risultato può essere ottimo, ma richiede parte della potenza grafica e può aggiungere un lieve ritardo ai comandi.",
    });
  });

  it("distinguishes battery health from charge and capacity", () => {
    const batteryHealth = terms.find((term) => term.id === "battery-health");

    expect(batteryHealth?.termIt).toBe("Stato di salute della batteria");
  });

  it("uses natural German terminology for generated frames and battery health", () => {
    expect(terms.find((term) => term.id === "frame-gen")).toMatchObject({
      termDe: "Frame-Generierung",
      de: "Das Gerät berechnet zusätzliche Bilder und fügt sie zwischen den echten Frames ein, damit Bewegungen flüssiger wirken. Das Ergebnis kann sehr gut aussehen, benötigt aber einen Teil der Grafikleistung und kann die Eingabeverzögerung leicht erhöhen.",
    });
    expect(terms.find((term) => term.id === "battery-health")?.termDe)
      .toBe("Akkuzustand");
  });

  it("uses natural Brazilian terminology for generated frames and battery health", () => {
    expect(terms.find((term) => term.id === "frame-gen")).toMatchObject({
      termPtBR: "Geração de quadros",
      ptBR: "O dispositivo calcula quadros extras e os insere entre os quadros reais para deixar o movimento mais fluido. O resultado pode ficar excelente, mas usa parte do desempenho gráfico e pode aumentar um pouco a latência dos controles.",
    });
    expect(terms.find((term) => term.id === "battery-health")?.termPtBR)
      .toBe("Saúde da bateria");
    expect(terms.find((term) => term.id === "gpu")?.termPtBR)
      .toBe("GPU (processador gráfico)");
    expect(terms.find((term) => term.id === "temp")?.ptBR)
      .toBe("Indica a temperatura do chip em graus. É normal ela subir durante o jogo. As ventoinhas e o TDP ajudam a mantê-la sob controle e a proteger o dispositivo.");
  });

  it("does not use em dashes in Brazilian Portuguese text", () => {
    const brazilianPortuguese = CATEGORIES.flatMap((category) => [
      category.ptBR,
      ...category.terms.flatMap((term) => [term.termPtBR, term.ptBR]),
    ]);

    expect(brazilianPortuguese.some((value) => value.includes("—"))).toBe(false);
  });

  it("does not use em dashes in French text", () => {
    const french = CATEGORIES.flatMap((category) => [
      category.fr,
      ...category.terms.flatMap((term) => [term.termFr, term.fr]),
    ]);

    expect(french.some((value) => value.includes("—"))).toBe(false);
  });

  it("uses natural French terminology for generated frames and battery health", () => {
    expect(terms.find((term) => term.id === "frame-gen")?.termFr).toBe("Génération d'images");
    expect(terms.find((term) => term.id === "battery-health")?.termFr).toBe("Santé de la batterie");
    expect(terms.find((term) => term.id === "fan-curve")?.termFr).toBe("Courbe de ventilation");
  });

  it("uses natural Simplified Chinese terminology for generated frames and battery health", () => {
    expect(terms.find((term) => term.id === "frame-gen")).toMatchObject({
      termZhCN: "帧生成",
    });
    expect(terms.find((term) => term.id === "battery-health")?.termZhCN).toBe("电池健康度");
    expect(terms.find((term) => term.id === "charge-limit")?.termZhCN).toBe("充电上限");
    expect(terms.find((term) => term.id === "fan-curve")?.termZhCN).toBe("风扇曲线");
    expect(terms.find((term) => term.id === "qam")?.termZhCN).toBe("快速访问菜单 (QAM)");
  });

  it("does not use em dashes in Simplified Chinese text", () => {
    const chinese = CATEGORIES.flatMap((category) => [
      category.zhCN,
      ...category.terms.flatMap((term) => [term.termZhCN ?? "", term.zhCN ?? ""]),
    ]);

    expect(chinese.some((value) => value.includes("—"))).toBe(false);
  });
});

describe("pick", () => {
  it("returns the matching language", () => {
    const entry = { es: "hola", en: "hi", it: "ciao", de: "hallo", ptBR: "olá", fr: "salut", zhCN: "你好" };
    expect(pick(entry, "es")).toBe("hola");
    expect(pick(entry, "en")).toBe("hi");
    expect(pick(entry, "it")).toBe("ciao");
    expect(pick(entry, "de")).toBe("hallo");
    expect(pick(entry, "pt-BR")).toBe("olá");
    expect(pick(entry, "fr")).toBe("salut");
    expect(pick(entry, "zh-CN")).toBe("你好");
  });

  it("falls back to English when a Simplified Chinese entry is missing", () => {
    expect(pick({ es: "hola", en: "hi", it: "ciao", de: "hallo", ptBR: "olá", fr: "salut" }, "zh-CN")).toBe("hi");
  });

  it("uses the Italian display term without changing Spanish or English", () => {
    const entry: GlossaryTerm = {
      id: "battery",
      term: "Salud de la batería",
      termIt: "Stato di salute della batteria",
      termDe: "Akkuzustand",
      termPtBR: "Saúde da bateria",
      termFr: "Santé de la batterie",
      es: "estado",
      en: "health",
      it: "stato",
      de: "Zustand",
      ptBR: "saúde",
      fr: "santé",
    };

    expect(pickTerm(entry, "es")).toBe("Salud de la batería");
    expect(pickTerm(entry, "en")).toBe("Salud de la batería");
    expect(pickTerm(entry, "it")).toBe("Stato di salute della batteria");
    expect(pickTerm(entry, "de")).toBe("Akkuzustand");
    expect(pickTerm(entry, "pt-BR")).toBe("Saúde da bateria");
    expect(pickTerm(entry, "fr")).toBe("Santé de la batterie");
  });
});
