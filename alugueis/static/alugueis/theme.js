(function () {
  var CHAVE = "controle-alugueis-tema";
  var raiz = document.documentElement;

  function temaPreferido() {
    try {
      var salvo = localStorage.getItem(CHAVE);
      if (salvo === "light" || salvo === "dark") {
        return salvo;
      }
    } catch (e) {
      // Ignora indisponibilidade de localStorage (ex.: navegação restrita).
    }
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  }

  function atualizarBotao(tema) {
    var botao = document.getElementById("btn-alternar-tema");
    if (!botao) {
      return;
    }
    var escuro = tema === "dark";
    botao.textContent = escuro ? "Modo claro" : "Modo escuro";
    botao.setAttribute("aria-pressed", escuro ? "true" : "false");
    botao.setAttribute(
      "aria-label",
      escuro ? "Ativar modo claro" : "Ativar modo escuro"
    );
  }

  function aplicarTema(tema) {
    raiz.setAttribute("data-theme", tema);
    atualizarBotao(tema);
  }

  aplicarTema(temaPreferido());

  document.addEventListener("DOMContentLoaded", function () {
    atualizarBotao(raiz.getAttribute("data-theme") || "light");
    var botao = document.getElementById("btn-alternar-tema");
    if (!botao) {
      return;
    }
    botao.addEventListener("click", function () {
      var proximo = raiz.getAttribute("data-theme") === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(CHAVE, proximo);
      } catch (e) {
        // Sem persistência, ainda alterna durante a sessão atual.
      }
      aplicarTema(proximo);
    });
  });
})();
