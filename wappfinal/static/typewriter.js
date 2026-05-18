(function () {
    let started = false;

    function setText(el, text) {
        if (el) {
            el.textContent = text || "";
        }
    }

    function revealBlock(container) {
        if (container) {
            container.classList.add("ai-revealed");
        }
    }

    function renderHeroBrief(brief) {
        const block = document.querySelector(".ai-body") || document.querySelector(".hero-ai-block");
        const currentEl = document.querySelector(".ai-brief-current");
        const alertEl = document.querySelector(".ai-brief-alert");
        const actionsEl = document.querySelector(".ai-brief-actions");
        const tomorrowEl = document.querySelector(".ai-brief-tomorrow");

        if (!currentEl || !brief) {
            return;
        }

        setText(currentEl, brief.current || "");
        setText(alertEl, brief.alert || "");

        if (actionsEl) {
            actionsEl.innerHTML = "";
            (brief.actions || []).forEach((line) => {
                const li = document.createElement("li");
                li.textContent = line;
                actionsEl.appendChild(li);
            });
        }

        setText(tomorrowEl, brief.tomorrow || "");
        revealBlock(block);
    }

    document.addEventListener("DOMContentLoaded", () => {
        if (started) {
            return;
        }
        started = true;

        const dataEl = document.getElementById("ai-summary-data");
        if (!dataEl) {
            return;
        }

        let data;
        try {
            data = JSON.parse(dataEl.textContent);
        } catch (_e) {
            return;
        }

        if (data && data.current) {
            renderHeroBrief(data);
            return;
        }

        const outputEl = document.getElementById("ai-summary-output");
        if (outputEl) {
            const text = typeof data === "string" ? data : JSON.stringify(data);
            setText(outputEl, text);
            outputEl.closest(".hero-ai")?.classList.add("ai-revealed");
        }
    });
})();
