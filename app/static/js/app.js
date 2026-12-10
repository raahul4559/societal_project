(() => {
  const sidebar = document.querySelector("#app-sidebar");
  const sidebarToggle = document.querySelector("[data-sidebar-toggle]");
  const backdrop = document.querySelector("[data-sidebar-backdrop]");
  const notificationToggle = document.querySelector("[data-notification-toggle]");
  const notificationPanel = document.querySelector("#notification-panel");
  const mobileViewport = window.matchMedia("(max-width: 860px)");

  if (!sidebar || !sidebarToggle || !backdrop) {
    return;
  }

  sidebar.inert = mobileViewport.matches;

  const closeSidebar = ({ restoreFocus = false } = {}) => {
    sidebar.classList.remove("is-open");
    sidebarToggle.setAttribute("aria-expanded", "false");
    sidebarToggle.setAttribute("aria-label", "Open navigation menu");
    sidebar.inert = mobileViewport.matches;
    backdrop.hidden = true;
    document.body.classList.remove("navigation-open");
    if (restoreFocus) {
      sidebarToggle.focus();
    }
  };

  const openSidebar = () => {
    sidebar.classList.add("is-open");
    sidebar.inert = false;
    sidebarToggle.setAttribute("aria-expanded", "true");
    sidebarToggle.setAttribute("aria-label", "Close navigation menu");
    backdrop.hidden = false;
    document.body.classList.add("navigation-open");
    sidebar.querySelector("a")?.focus();
  };

  sidebarToggle.addEventListener("click", () => {
    if (sidebarToggle.getAttribute("aria-expanded") === "true") {
      closeSidebar({ restoreFocus: true });
    } else {
      openSidebar();
    }
  });

  backdrop.addEventListener("click", () => closeSidebar({ restoreFocus: true }));
  sidebar.addEventListener("click", (event) => {
    if (event.target.closest("a") && mobileViewport.matches) {
      closeSidebar();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Tab" &&
      mobileViewport.matches &&
      sidebarToggle.getAttribute("aria-expanded") === "true"
    ) {
      const firstLink = sidebar.querySelector("a[href]");
      if (event.shiftKey && document.activeElement === firstLink) {
        event.preventDefault();
        sidebarToggle.focus();
      } else if (!event.shiftKey && document.activeElement === sidebarToggle) {
        event.preventDefault();
        firstLink?.focus();
      }
    }

    if (event.key === "Escape") {
      if (sidebarToggle.getAttribute("aria-expanded") === "true") {
        closeSidebar({ restoreFocus: true });
      }
      if (notificationPanel && !notificationPanel.hidden) {
        notificationPanel.hidden = true;
        notificationToggle.setAttribute("aria-expanded", "false");
        notificationToggle.focus();
      }
    }
  });

  mobileViewport.addEventListener("change", (event) => {
    closeSidebar();
  });

  if (notificationToggle && notificationPanel) {
    notificationToggle.addEventListener("click", () => {
      const isOpening = notificationPanel.hidden;
      notificationPanel.hidden = !isOpening;
      notificationToggle.setAttribute("aria-expanded", String(isOpening));
    });

    document.addEventListener("click", (event) => {
      if (
        !notificationPanel.hidden &&
        !notificationPanel.contains(event.target) &&
        !notificationToggle.contains(event.target)
      ) {
        notificationPanel.hidden = true;
        notificationToggle.setAttribute("aria-expanded", "false");
      }
    });
  }
})();
