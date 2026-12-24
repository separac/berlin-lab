import type { GeometryOption, TextureOption } from "../variants";

export interface Note {
  /** AI-changed data (rule 4: labelled as such). */
  ai: boolean;
  text: string;
}

/**
 * Labels for the variant on screen (rule 4): what was changed and how far to trust it.
 * The HUD shows a chip whenever this list is not empty; the texts sit in the layers panel.
 */
export function variantNotes(geometry: GeometryOption, texture: TextureOption): Note[] {
  const notes: Note[] = [];
  if (geometry === "splats") {
    notes.push({
      ai: false,
      text: "Splats im Ausschnitt aus dem Fotomesh abgeleitet (ein Fleck pro Texturstück, entschattete Textur); Schatten aus LoD2-Dächern per Höhenkarte. Technik-Test, kein Mehr an Fotorealismus.",
    });
  }
  if (geometry === "lod2" || texture === "original") return notes;
  if (texture === "preserved") {
    return [
      {
        ai: false,
        text: "Original-Fotomesh mit unveränderter Gebäudegeometrie und Ausschnitten der Originaltexturen in voller Auflösung. Erkannte Kronen außerhalb der geschützten Gebäudegrundrisse sind durch Baumgeometrie ersetzt. Boden unter entfernten Kronen ist geschätzt.",
      },
    ];
  }
  if (texture === "facades") {
    return [
      {
        ai: false,
        text: "Wände neu gebaut: Lage und Größe der Fenster, Balkone und Putzfarben sind aus dem entzerrten Fotomesh gelesen. Wo Bäume oder Balkone die Wand verdecken, setzen Fenster die gemessenen Achsen fort. Laibungstiefe, Sprossen und Geländer sind modelliert, nicht gemessen; ebenso Kaimauern und Wellen, der Wasserstand ist gemessen. Keine KI.",
      },
    ];
  }
  if (texture === "procedural") {
    return [
      {
        ai: false,
        text: "Pilot Prenzlauer Berg: amtliche LoD2-Gebäudehüllen und gemessene Baumdaten. Fenster, Putz, Straßenbelag und Baumformen sind modelliert, nicht vermessen. Dachtexturen aus höhengeprüftem Bildflug, wo verfügbar; sonst generiert. Stadtgenerator, kein Foto.",
      },
    ];
  }
  notes.push({
    ai: false,
    text: "Textur verändert: Schatten des Bildflugs (Mitte Juni bis Anfang Juli, ca. 15:40) per Raycast aus der Geometrie erkannt und aufgehellt. Darstellung, keine Messung.",
  });
  switch (texture) {
    case "ai":
      notes.push({
        ai: true,
        text: "KI-verändert: In der Nahstufe hat Real-ESRGAN die Fotos doppelt so fein gerechnet. Feine Muster können erfunden sein. Test, keine Messung.",
      });
      break;
    case "block":
      notes.push({
        ai: false,
        text: "Block Alte Nationalgalerie/Kolonnadenhof: Textur ohne KI neu in 5 cm gebacken, als fairer Vergleich zu den KI-Varianten.",
      });
      break;
    case "seedvr2":
    case "flux2":
    case "flux2berlin":
      notes.push({
        ai: true,
        text: `KI-verändert: Im Block Alte Nationalgalerie/Kolonnadenhof hat ${
          texture === "seedvr2"
            ? "SeedVR2"
            : texture === "flux2berlin"
              ? "FLUX.2 Klein mit Berlin-LoRA (gelernt aus 18 Paaren Render/Foto dieses Ortes)"
              : "FLUX.2 Klein"
        } 105 gerenderte Ansichten geschärft, das Ergebnis ist in die Textur zurückgebacken. Details sind plausibel, nicht gemessen. Test.`,
      });
      break;
    case "splatsberlin":
      notes.push({
        ai: true,
        text: "KI-verändert: Im Block Alte Nationalgalerie/Kolonnadenhof ersetzen Gaussian Splats das Mesh. Sie sind direkt auf 105 Ansichten trainiert, die FLUX.2 Klein mit Berlin-LoRA geschärft hat. Details sind plausibel, nicht gemessen; abseits der Trainingsblickwinkel können Schlieren auftreten. Test.",
      });
      break;
    case "hybridselect":
      notes.push({
        ai: true,
        text: "KI-verändert: Hybrid-Geometrie (LoD2, Laserscan 2025, Fotomesh bei Säulen und Vorbauten), jede Fläche trägt genau eines der 105 Bilder, die FLUX.2 Klein mit Berlin-LoRA geschärft hat, statt eines Mittelwerts. Details plausibel, nicht gemessen; an Nähten zwischen zwei Bildern sind Sprünge möglich. Test.",
      });
      break;
    case "hybridtrellis":
      notes.push({
        ai: true,
        text: "KI-verändert: Die Alte Nationalgalerie ist ein KI-3D-Modell (TRELLIS.2 aus drei FLUX.2-Ansichten), auf LoD2 und Fotomesh eingepasst; die Freitreppe stammt aus dem Bestand. Jede Fläche trägt eines der 105 KI-Bilder. Form und Details plausibel, nicht gemessen. Test.",
      });
      break;
    case "clean":
    case "photo":
      notes.push({
        ai: false,
        text:
          "Pilot Museumsinsel: Gebäude aus Fotomesh erhalten, Boden unter Kronen interpoliert; Baummodelle aus vorhandenen Baum- und Laserdaten. " +
          (texture === "photo"
            ? "Ausgewählte Fassaden tragen ausgerichtete echte Fotos. Nicht belegte Bereiche behalten die Referenztextur."
            : "Textur aus der vorhandenen Aufnahme, ohne KI."),
      });
      break;
    case "hybrid":
      notes.push({
        ai: false,
        text: "Hybrid-Test: Wände und Dächer aus LoD2, Dachaufbauten und Gelände aus dem Laserscan 2025, Fotomesh nur bei Säulen und Vorbauten. Bäume als Modelle: Stamm, Kronenansatz und Astverteilung aus dem unbelaubten Laserscan, Kronenumriss aus dem Luftbild, Zweige und Blätter generiert. Textur ohne KI.",
      });
      break;
    case "hybridflux":
      notes.push({
        ai: true,
        text: "Hybrid-Test mit KI-Textur: FLUX.2 Klein hat 105 Ansichten geschärft, zurückgebacken auf LoD2-Wände und -Dächer. Bäume und Dachaufbauten aus dem Laserscan 2025, Zweige und Blätter generiert. Texturdetails plausibel, nicht gemessen.",
      });
      break;
  }
  return notes;
}
