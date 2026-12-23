(function () {
  try {
    var t = window.localStorage.getItem("ira-theme");
    if (t === "light" || t === "dark") {
      document.documentElement.setAttribute("data-theme", t);
    }
    var d = window.localStorage.getItem("ira-density");
    if (d === "compact" || d === "comfortable") {
      document.documentElement.setAttribute("data-density", d);
    }
  } catch (e) {
    // Ignore restricted storage access
  }
})();
