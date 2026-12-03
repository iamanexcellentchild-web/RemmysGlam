/* Remmy's Glam — small progressive enhancements. Everything works without JS too. */
(function () {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
  const body = document.body;

  // Mobile nav drawer
  const navToggle = $("[data-nav-open]");
  const setNav = (open) => {
    body.classList.toggle("nav-open", open);
    if (navToggle) navToggle.setAttribute("aria-expanded", String(open));
  };
  if (navToggle) navToggle.addEventListener("click", () => setNav(true));
  $$("[data-nav-close]").forEach((el) => el.addEventListener("click", () => setNav(false)));

  // Dashboard sidebar
  $$("[data-dash-open]").forEach((el) => el.addEventListener("click", () => body.classList.add("dash-open")));
  $$("[data-dash-close]").forEach((el) => el.addEventListener("click", () => body.classList.remove("dash-open")));

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { setNav(false); body.classList.remove("dash-open"); }
  });

  // Search panel
  const searchBtn = $("[data-search-toggle]");
  const searchPanel = $("#searchPanel");
  if (searchBtn && searchPanel) {
    searchBtn.addEventListener("click", () => {
      const open = searchPanel.hidden;
      searchPanel.hidden = !open;
      searchBtn.setAttribute("aria-expanded", String(open));
      if (open) { const input = $("input", searchPanel); if (input) input.focus(); }
    });
  }

  // Announcement bar (remembered per browser)
  const announce = $("[data-announce]");
  if (announce) {
    try { if (localStorage.getItem("rg-announce-closed") === "1") announce.hidden = true; } catch (e) {}
    const close = $("[data-announce-close]", announce);
    if (close) close.addEventListener("click", () => {
      announce.hidden = true;
      try { localStorage.setItem("rg-announce-closed", "1"); } catch (e) {}
    });
  }

  // Toasts: dismiss + auto-hide
  $$(".toast").forEach((toast, i) => {
    const hide = () => { toast.classList.add("is-leaving"); setTimeout(() => toast.remove(), 300); };
    const btn = $("[data-dismiss]", toast);
    if (btn) btn.addEventListener("click", hide);
    setTimeout(hide, 4500 + i * 400);
  });

  // Quantity steppers
  $$("[data-qty]").forEach((wrap) => {
    const input = $("input[type=number]", wrap);
    if (!input) return;
    $$("[data-step]", wrap).forEach((btn) => {
      btn.addEventListener("click", () => {
        const min = Number(input.min || 0), max = Number(input.max || 99);
        const next = Math.min(max, Math.max(min, (Number(input.value) || 0) + Number(btn.dataset.step)));
        if (String(next) === input.value) return;
        input.value = next;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });
  });

  // Auto-submit filter forms and bag quantity forms
  $$("form[data-autosubmit]").forEach((form) => {
    let timer;
    form.addEventListener("change", (e) => {
      if (e.target.matches("select, input[type=number]")) {
        clearTimeout(timer);
        timer = setTimeout(() => form.requestSubmit ? form.requestSubmit() : form.submit(), 350);
      }
    });
  });

  // Dashboard: live image preview, size check before uploading, "remove photo" feedback
  $$("input[type=file][data-preview]").forEach((input) => {
    const box = document.getElementById(input.dataset.preview);
    if (!box) return;
    const original = box.innerHTML;
    const maxMb = Number(input.dataset.maxMb || 0);
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      input.setCustomValidity("");
      if (!file) { box.innerHTML = original; return; }
      if (maxMb && file.size > maxMb * 1024 * 1024) {
        input.setCustomValidity(`This photo is ${(file.size / 1048576).toFixed(1)} MB. Please use one under ${maxMb} MB.`);
        input.reportValidity();
      }
      const img = document.createElement("img");
      img.alt = "New photo preview";
      img.src = URL.createObjectURL(file);
      box.replaceChildren(img);
      box.classList.remove("is-removing");
    });
    const clear = document.getElementById(`${input.name}-clear_id`);
    if (clear) clear.addEventListener("change", () => box.classList.toggle("is-removing", clear.checked));
  });

  // Show / hide password
  $$("input[type=password]").forEach((input) => {
    const wrap = document.createElement("div");
    wrap.className = "pw-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pw-toggle";
    btn.setAttribute("aria-label", "Show password");
    btn.innerHTML = '<i class="fa-regular fa-eye"></i>';
    btn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.innerHTML = `<i class="fa-regular ${show ? "fa-eye-slash" : "fa-eye"}"></i>`;
      input.focus();
    });
    wrap.appendChild(btn);
  });

  // Dashboard: bulk-select products
  const bulk = $("[data-bulk]");
  if (bulk) {
    const items = $$("[data-bulk-item]");
    const all = $("[data-select-all]", bulk);
    const count = $("[data-bulk-count]", bulk);
    const update = () => {
      const n = items.filter((i) => i.checked).length;
      if (count) count.textContent = n ? `${n} selected` : "";
      if (all) { all.checked = n > 0 && n === items.length; all.indeterminate = n > 0 && n < items.length; }
      bulk.classList.toggle("has-selection", n > 0);
    };
    if (all) all.addEventListener("change", () => { items.forEach((i) => { i.checked = all.checked; }); update(); });
    items.forEach((i) => i.addEventListener("change", update));
    bulk.addEventListener("submit", (e) => {
      if (!items.some((i) => i.checked)) { e.preventDefault(); if (count) count.textContent = "Tick at least one product first."; }
    });
    update();
  }

  // Ask before destructive one-click actions (e.g. "Remove photo")
  $$("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => { if (!window.confirm(form.dataset.confirm)) e.preventDefault(); });
  });

  // Copy-to-clipboard buttons
  $$("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const field = document.getElementById(btn.dataset.copy);
      if (!field) return;
      const label = btn.innerHTML;
      try {
        await navigator.clipboard.writeText(field.value);
      } catch (e) {
        field.select();
        document.execCommand("copy");
      }
      btn.innerHTML = '<i class="fa-solid fa-check"></i> Copied';
      setTimeout(() => { btn.innerHTML = label; }, 2000);
    });
  });

  // Landing page background video. Without JS (or for visitors who asked for reduced
  // motion or data saving) the still poster image shows instead.
  const video = $("[data-landing-video]");
  if (video) {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const saveData = navigator.connection && navigator.connection.saveData;
    if (!reduceMotion && !saveData) {
      $$("source[data-src]", video).forEach((source) => { source.src = source.dataset.src; });
      video.load();
      const playing = video.play();
      if (playing) playing.catch(() => {}); // autoplay refused: the poster stays

      const toggle = $("[data-video-toggle]");
      if (toggle) {
        const sync = () => {
          toggle.innerHTML = video.paused ? '<i class="fa-solid fa-play"></i>' : '<i class="fa-solid fa-pause"></i>';
          toggle.setAttribute("aria-label", video.paused ? "Play background video" : "Pause background video");
        };
        video.addEventListener("play", sync);
        video.addEventListener("pause", sync);
        toggle.addEventListener("click", () => { if (video.paused) video.play(); else video.pause(); });
        toggle.hidden = false;
        sync();
      }
    }
  }
})();
