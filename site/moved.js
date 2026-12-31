// The script of the 404 page of the site of Math 3.0 (site/moved.js of tamnd/math3-agent; build.sh copies it to
// public/js/moved.js and puts it into the head of public/404.html). The site has no Worker code for the URLs with no
// file: Cloudflare gives each of them 404.html with status 404, and this script then looks at the path.
//
// - The old URL of a section that is now on the page of another section of its chapter (MHB_JOIN_KB) goes to its
//   anchor there: /read/moved.json (mhb site pages) has {"<code>/<chapter>/": {"<section>": "<page>/#<anchor>"}},
//   the same for each language, so /vi/read/a1/ch/sec/ goes to /vi/read/a1/ch/page/#sec-sec. A fragment of the old
//   URL (an equation, a theorem) wins over the anchor of the section: each id stays as it was.
//   _redirects has a 301 rule for as many of them as fit; this script takes the rest, and each URL without the
//   slash at the end (a rule of _redirects takes only the URL as it is written).
// - The old page of the notes or the summary of a chapter goes to its place on the chapter page (the rules of
//   _redirects take only the URL with the slash).
// - Another path in a volume gets a link to the first page of the volume, in the language of the path.
// On the site of a shelf (MHB_SHELVES=1, mhb/shelves.py) the links of 404.html name the host of the home page, so the
// script finds them by their path, and a changed link keeps its host.
(function () {
  "use strict";
  var WORDS = {
    en: {lost: "This page does not exist.", volume: "Go to the first page of volume "},
    vi: {lost: "Trang này không tồn tại.",
         why: "Địa chỉ có thể sai, hoặc trang này chưa có trên trang web.",
         volume: "Đi tới trang đầu của tập ",
         home: "Về trang chủ của Math 3.0",
         map: "Xem bản đồ của Math 3.0"}
  };
  var FOLDED = {notes: true, summary: true};
  // [/<lang>]/read/<code>[/<chapter>[/<section>]][/]
  var PATH = /^(?:\/([a-z]{2,3}(?:-[A-Za-z0-9]+)?))?\/read\/([A-Za-z0-9-]+)(?:\/([^\/]+)(?:\/([^\/]+))?)?\/?$/;
  var m = PATH.exec(location.pathname);
  if (!m) return;
  var lang = m[1] || "", code = m[2], chapter = m[3], section = m[4];
  var read = (lang ? "/" + lang : "") + "/read/";

  function go(to) {
    var at = to.indexOf("#");
    var hash = location.hash || (at < 0 ? "" : to.slice(at));
    location.replace(read + (at < 0 ? to : to.slice(0, at)) + location.search + hash);
  }

  function link(main, path) {
    return Array.prototype.find.call(main.querySelectorAll("a[href]"), function (a) { return a.pathname === path; });
  }

  function lost() {          // the text of the language of the path, and a link to the volume
    var w = WORDS[lang] || WORDS.en, main = document.getElementById("main");
    if (!main) return;
    if (lang && WORDS[lang]) {          // the page is in English: the text of the language of the path
      document.documentElement.lang = lang;
      var h = main.querySelector("h1"), why = main.querySelector(".lede");
      var home = link(main, "/"), map = link(main, "/map/");
      if (h) h.textContent = w.lost;
      if (why) why.textContent = w.why;
      if (home) {
        home.href = home.origin + "/" + lang + "/";
        home.textContent = w.home;
      }
      if (map) map.textContent = w.map;
    }
    if (!chapter) return;               // /read/<code>/ itself
    var p = document.createElement("p"), a = document.createElement("a");
    a.href = read + code + "/";
    a.textContent = w.volume + code.toUpperCase();
    p.appendChild(a);
    main.appendChild(p);
  }

  if (section && FOLDED[section]) {
    go(code + "/" + chapter + "/#" + section);
    return;
  }
  if (!section) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", lost); else lost();
    return;
  }
  fetch("/read/moved.json").then(function (r) { return r.ok ? r.json() : {}; }).then(function (map) {
    var to = (map[code + "/" + chapter + "/"] || {})[section];
    if (to) go(code + "/" + chapter + "/" + to); else lost();
  }).catch(lost);
})();
