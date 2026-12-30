const data = window.DATA || { values: [], matchs: 0 };
const liste = document.getElementById("liste");
const filtre = document.getElementById("filtre");
const date = d => new Date(d).toLocaleString("fr-FR", { timeZone: "Africa/Abidjan", dateStyle: "short", timeStyle: "short" });

function ajouter(parent, balise, texte, classe) {
  const e = document.createElement(balise);
  e.textContent = texte;
  if (classe) e.className = classe;
  parent.appendChild(e);
  return e;
}

function afficher() {
  const q = filtre.value.toLowerCase();
  liste.textContent = "";
  const visibles = data.values.filter(v =>
    new Date(v.debut) > new Date() &&
    `${v.match} ${v.ligue} ${v.marche} ${v.bookmaker}`.toLowerCase().includes(q));
  if (!visibles.length) ajouter(liste, "p", "Aucun value bet pour le moment.");
  for (const v of visibles) {
    const c = ajouter(liste, "div", "", "carte");
    ajouter(c, "span", `+${v.value} %`, "value");
    ajouter(c, "small", `${v.ligue} · ${date(v.debut)}`);
    ajouter(c, "h3", v.match);
    ajouter(c, "div", `${v.marche} ${v.periode} ${v.ligne} → ${v.choix}`);
    ajouter(c, "div", `${v.bookmaker} : cote ${v.cote} · Probabilité : ${v.proba} %`);
    ajouter(c, "small", `Ailleurs (Betclic, PremierBet, SportCash) : value si cote ≥ ${v.cote_min}`);
  }
}

document.getElementById("info").textContent = data.maj
  ? `Mis à jour le ${date(data.maj)} · ${data.matchs} matchs analysés`
  : "Pas encore de données : lance python update.py";
filtre.addEventListener("input", afficher);
afficher();