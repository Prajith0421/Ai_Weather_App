(function () {
    const form = document.getElementById("weather-search-form");
    if (!form) {
        return;
    }

    const latInput = document.getElementById("lat-input");
    const lonInput = document.getElementById("lon-input");
    const detectInput = document.getElementById("detect-mode-input");
    const cityInput = document.getElementById("city-input");
    const locateBtn = document.getElementById("locate-btn");
    const overlay = document.getElementById("locating-overlay");
    const overlayTitle = document.getElementById("locating-title");
    const overlayDetail = document.getElementById("locating-detail");
    const locationHint = document.getElementById("location-hint");

    const geoOptions = {
        enableHighAccuracy: true,
        timeout: 20000,
        maximumAge: 0,
    };

    function showLoading(show, title, detail) {
        if (overlay) {
            overlay.classList.toggle("hidden", !show);
        }
        if (overlayTitle && title) {
            overlayTitle.textContent = title;
        }
        if (overlayDetail && detail) {
            overlayDetail.textContent = detail;
        }
    }

    function showHint(message, isError) {
        if (!locationHint) {
            return;
        }
        locationHint.textContent = message;
        locationHint.classList.toggle("location-hint-error", Boolean(isError));
        locationHint.classList.remove("hidden");
    }

    function clearLocationFields() {
        latInput.value = "";
        lonInput.value = "";
        detectInput.value = "";
    }

    function submitGps(lat, lon) {
        clearLocationFields();
        latInput.value = Number(lat).toFixed(6);
        lonInput.value = Number(lon).toFixed(6);
        form.submit();
    }

    function submitIpFallback() {
        clearLocationFields();
        detectInput.value = "ip";
        showLoading(true, "Finding approximate location…", "Using your network connection");
        form.submit();
    }

    function detectWithGps(allowIpFallback) {
        showLoading(
            true,
            "Getting your GPS location…",
            "Allow location access in your browser for accurate results"
        );

        if (!navigator.geolocation) {
            if (allowIpFallback) {
                submitIpFallback();
            } else {
                showLoading(false);
                showHint(
                    "GPS is not available in this browser. Search for your city above, or use approximate location.",
                    true
                );
            }
            return;
        }

        navigator.geolocation.getCurrentPosition(
            (position) => {
                const accuracy = position.coords.accuracy;
                if (accuracy > 25000 && allowIpFallback) {
                    const useIp = window.confirm(
                        "Your browser only provided an approximate location (" +
                            Math.round(accuracy / 1000) +
                            " km accuracy). Use approximate network location instead?"
                    );
                    if (useIp) {
                        submitIpFallback();
                        return;
                    }
                }
                submitGps(position.coords.latitude, position.coords.longitude);
            },
            (error) => {
                showLoading(false);
                let message =
                    "Could not get your precise location. Search for your city above.";

                if (error.code === error.PERMISSION_DENIED) {
                    message =
                        "Location permission denied. Search for your city above, or allow location access and click My location.";
                } else if (error.code === error.TIMEOUT) {
                    message =
                        "Location timed out. Try again with My location, or search for your city.";
                }

                if (allowIpFallback) {
                    const useIp = window.confirm(
                        message + "\n\nUse approximate location from your internet connection instead?"
                    );
                    if (useIp) {
                        submitIpFallback();
                        return;
                    }
                }

                showHint(message, true);
            },
            geoOptions
        );
    }

    if (locateBtn) {
        locateBtn.addEventListener("click", () => {
            if (cityInput) {
                cityInput.value = "";
            }
            detectWithGps(true);
        });
    }

    form.addEventListener("submit", () => {
        const city = cityInput ? cityInput.value.trim() : "";
        if (city) {
            clearLocationFields();
        }
    });

    const hasResults = document.body.dataset.hasResults === "true";
    const autoLocate = document.body.dataset.autoLocate === "true";

    if (autoLocate && !hasResults) {
        detectWithGps(false);
    }
})();
