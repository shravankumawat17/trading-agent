(function () {
  try {
    var t = window.localStorage.getItem("ira-theme-v3");
    if (t === "light" || t === "dark") {
      document.documentElement.setAttribute("data-theme", t);
    } else {
      document.documentElement.setAttribute("data-theme", "light");
    }
    var d = window.localStorage.getItem("ira-density");
    if (d === "compact" || d === "comfortable") {
      document.documentElement.setAttribute("data-density", d);
    }
    var n = window.localStorage.getItem("ira-nav-layout");
    document.documentElement.setAttribute("data-nav-layout", n === "vertical" ? "vertical" : "horizontal");
  } catch (e) {
    // Ignore restricted storage access
  }
})();
