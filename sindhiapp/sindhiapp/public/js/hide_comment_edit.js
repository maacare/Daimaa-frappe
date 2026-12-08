// Globally hide Edit/Delete buttons on comments — makes all comments read-only
(function () {
    "use strict";

    var STYLE_ID = "sindhiapp-hide-comment-edit";

    function injectStyle() {
        if (document.getElementById(STYLE_ID)) return;
        var style = document.createElement("style");
        style.id = STYLE_ID;
        style.textContent = [
            /* Frappe v13/v14/v15 — data-action selectors */
            "[data-action='edit_comment'],",
            "[data-action='delete_comment'],",
            /* text-based link buttons inside timeline */
            ".timeline-content .action-btn,",
            ".timeline-content .edit-btn,",
            ".timeline-content .delete-btn,",
            /* generic .edit/.close anchors inside timeline */
            ".timeline-item a.edit,",
            ".timeline-item a.close,",
            /* Save / Dismiss shown while editing — collapse the whole edit area */
            ".timeline-item .comment-input-wrapper,",
            ".timeline-item .comment-input-container,",
            ".timeline-item .edit-comment-box {",
            "    display: none !important;",
            "    pointer-events: none !important;",
            "    visibility: hidden !important;",
            "}"
        ].join("\n");
        document.head.appendChild(style);
    }

    function hideButtons() {
        // Target every "Edit" and "×" anchor/button inside a timeline comment
        var els = document.querySelectorAll(
            "[data-action='edit_comment'], [data-action='delete_comment'], " +
            ".timeline-content .action-btn, .timeline-content .edit-btn, " +
            ".timeline-content .delete-btn"
        );
        for (var i = 0; i < els.length; i++) {
            els[i].style.setProperty("display", "none", "important");
        }
    }

    // Inject the style tag immediately
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", injectStyle);
    } else {
        injectStyle();
    }

    // Watch for dynamically inserted comment nodes
    if (typeof MutationObserver !== "undefined") {
        var observer = new MutationObserver(function (mutations) {
            for (var i = 0; i < mutations.length; i++) {
                if (mutations[i].addedNodes.length) {
                    hideButtons();
                    return;
                }
            }
        });
        var startObserver = function () {
            observer.observe(document.body, { childList: true, subtree: true });
        };
        if (document.body) {
            startObserver();
        } else {
            document.addEventListener("DOMContentLoaded", startObserver);
        }
    }

    // Also hook into Frappe's router so it fires on every page navigation
    if (typeof frappe !== "undefined") {
        $(document).on("page-change", hideButtons);
        frappe.router && frappe.router.on && frappe.router.on("change", hideButtons);
    }
})();
