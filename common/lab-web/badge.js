(() => {
  "use strict";
  if (document.querySelector(".cse240-lab-badge")) return;

  const infoUrl = new URL("identity.json", document.currentScript.src);
  const key = "cse240-lab-badge-position";
  const badge = document.createElement("div");
  badge.className = "cse240-lab-badge";
  badge.tabIndex = 0;
  badge.title = "Drag to move, or use the arrow keys. Home resets the position.";
  badge.textContent = "Class Lab";
  document.body.append(badge);

  let x = 6;
  let y = 6;
  let drag;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (Number.isFinite(saved?.x) && Number.isFinite(saved?.y)) ({ x, y } = saved);
  } catch { /* The badge still works if storage is unavailable. */ }

  function move(nextX, nextY) {
    x = Math.max(0, Math.min(nextX, innerWidth - badge.offsetWidth));
    y = Math.max(0, Math.min(nextY, innerHeight - badge.offsetHeight));
    badge.style.left = `${x}px`;
    badge.style.top = `${y}px`;
  }

  function save() {
    try { localStorage.setItem(key, JSON.stringify({ x, y })); } catch { /* optional */ }
  }

  badge.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX - x, y: event.clientY - y };
    badge.setPointerCapture(event.pointerId);
  });
  badge.addEventListener("pointermove", (event) => {
    if (drag?.id === event.pointerId) move(event.clientX - drag.x, event.clientY - drag.y);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    badge.addEventListener(type, (event) => {
      if (drag?.id !== event.pointerId) return;
      drag = undefined;
      save();
    });
  }
  badge.addEventListener("keydown", (event) => {
    switch (event.key) {
      case "ArrowLeft": move(x - 10, y); break;
      case "ArrowRight": move(x + 10, y); break;
      case "ArrowUp": move(x, y - 10); break;
      case "ArrowDown": move(x, y + 10); break;
      case "Home": move(6, 6); break;
      default: return;
    }
    event.preventDefault();
    save();
  });
  window.addEventListener("resize", () => move(x, y));
  move(x, y);

  fetch(infoUrl, { cache: "no-store" }).then((response) => {
    if (!response.ok) throw new Error("Lab identity unavailable");
    return response.json();
  }).then(({ challenge, displayName, pwnId }) => {
    const match = /^lab-(\d+)$/.exec(challenge);
    const label = match ? `Class Lab ${match[1]}` : "Class Lab";
    const identity = [displayName, pwnId ? `pwn.college #${pwnId}` : ""].filter(Boolean);
    badge.textContent = [label, ...identity].join(" · ");
    move(x, y);
  }).catch(() => { /* Leave the lab badge visible if identity is unavailable. */ });
})();
