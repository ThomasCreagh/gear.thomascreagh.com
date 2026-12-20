// The one navigation bar for every signed-in page. Pages include
// <nav id="site-nav"></nav> and load this after constants.js and api.js.
(function renderNav() {
  const nav = document.getElementById("site-nav");
  if (!nav) return;
  // [href, label, shorter label for the phone tab bar]
  const links = [
    ["gear.html", "Browse"],
    ["myloans.html", "My Loans"],
    ["notes.html", "Notes"],
    ["about.html", "How It Works", "Help"],
  ];
  // Set by getMe(); only decides whether to show the link; the server checks access.
  if (localStorage.getItem("isAdmin") === "true") links.push(["admin.html", "Admin"]);

  const current = location.pathname.split("/").pop() || "gear.html";
  nav.innerHTML = `
    <a class="logo" href="gear.html">⛺ Gear <span class="version">v${VERSION}</span></a>
    <div class="links">
      ${links.map(([href, label, short]) =>
        `<a href="${href}" class="${href === current ? "current" : ""}">${short
          ? `<span class="label-long">${label}</span><span class="label-short">${short}</span>` : label}</a>`).join("")}
    </div>
    <a href="#" class="logout" onclick="logout(); return false;">Log out</a>`;
})();
