(function () {
    const THEME_KEY = "weather-theme";
    const TILE_DARK = "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png";
    const TILE_LIGHT = "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png";

    function debounce(fn, ms) {
        let timer;
        return function (...args) {
            clearTimeout(timer);
            timer = setTimeout(() => fn.apply(this, args), ms);
        };
    }

    function isLightTheme() {
        return document.body.classList.contains("theme-light");
    }

    function updateThemeIcon(themeIcon, isLight) {
        if (!themeIcon || typeof lucide === "undefined") {
            return;
        }
        themeIcon.setAttribute("data-lucide", isLight ? "sun" : "moon");
        lucide.createIcons();
    }

    function applyTheme(isLight) {
        const body = document.body;
        body.classList.toggle("theme-light", isLight);

        try {
            localStorage.setItem(THEME_KEY, isLight ? "light" : "dark");
        } catch (_e) {
            /* private browsing */
        }

        const themeIcon = document.getElementById("theme-icon");
        updateThemeIcon(themeIcon, isLight);

        if (window.weatherTileLayer) {
            window.weatherTileLayer.setUrl(isLight ? TILE_LIGHT : TILE_DARK);
        }

        if (typeof window.updateWeatherChartTheme === "function") {
            window.updateWeatherChartTheme(isLight);
        }
    }

    function loadSavedTheme() {
        try {
            return localStorage.getItem(THEME_KEY) === "light";
        } catch (_e) {
            return false;
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        const body = document.body;
        const isDesktop = body.classList.contains("desktop-app");

        if (loadSavedTheme()) {
            applyTheme(true);
        }

        document.body.classList.add("ui-ready");

        if (typeof lucide !== "undefined") {
            lucide.createIcons();
        }

        const themeToggle = document.getElementById("theme-toggle");
        if (themeToggle) {
            themeToggle.addEventListener("click", () => {
                applyTheme(!isLightTheme());
            });
        }

        function fixMapSize() {
            if (window.weatherMap) {
                window.weatherMap.invalidateSize({ animate: false, pan: false });
            }
        }

        if (window.weatherMap) {
            setTimeout(fixMapSize, 600);
            if (!isDesktop) {
                window.addEventListener("resize", debounce(fixMapSize, 250), { passive: true });
            }
        }
    });
})();
