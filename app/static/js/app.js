// Mínimo: origen del clic para la transición «inhalar» y rótulo del hexágono. Todo lo demás es HTML + CSS.
(() => {
  const root = document.documentElement;
  addEventListener("click", (e) => {
    if (e.target.closest("a[href]")) sessionStorage.setItem("vt-origin", e.clientX + "," + e.clientY);
  }, true);
  addEventListener("pagereveal", (e) => {
    // si el navegador aborta la transición (p. ej. la página ya se mostró) no es un error: simplemente no hay animación
    const vt = e.viewTransition;
    if (vt) [vt.ready, vt.finished, vt.updateCallbackDone].forEach((p) => p.catch(() => {}));
    const o = sessionStorage.getItem("vt-origin");
    if (!o) return;
    const [x, y] = o.split(",");
    root.style.setProperty("--vx", x + "px");
    root.style.setProperty("--vy", y + "px");
  });

  // Mapa de distritos: rótulo y contorno resaltado (un <path> aparte, siempre encima, para no reordenar el DOM)
  const map = document.querySelector(".dmap");
  if (map) {
    const cap = document.getElementById("hexcap"), hl = map.querySelector(".dhl"), base = cap.innerHTML;
    const show = (a) => {
      cap.innerHTML = ""; const s = document.createElement("strong"); s.textContent = a.dataset.name;
      cap.append(s, " · " + a.dataset.label + " (" + a.dataset.value + ")");
      hl.setAttribute("d", a.dataset.d); map.classList.add("on");
    };
    const hide = () => { cap.innerHTML = base; map.classList.remove("on"); };
    map.querySelectorAll("a.dist").forEach((a) => {
      ["mouseenter", "focus"].forEach((t) => a.addEventListener(t, () => show(a)));
      ["mouseleave", "blur"].forEach((t) => a.addEventListener(t, hide));
    });
  }
})();
