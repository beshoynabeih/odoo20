/*! minimal process/global shim for browser */
(function () {
  var w = window;
  w.global = w.global || w;               // some libs expect "global"
  w.process = w.process || {};
  w.process.env = w.process.env || {};
  if (!w.process.env.NODE_ENV) w.process.env.NODE_ENV = "production";
  w.process.browser = true;
})();
