(() => {
  const dataElement = document.querySelector("#dashboard-chart-data");
  if (!dataElement) {
    return;
  }

  const canvases = [
    ["species-distribution-chart", "species"],
    ["area-population-chart", "areas"],
    ["population-share-chart", "shares"],
  ];
  const emptyKeyByChart = Object.fromEntries(canvases);
  const showError = (chartName, message) => {
    const canvas = document.querySelector(`#${chartName}`);
    const emptyState = document.querySelector(
      `[data-chart-empty="${emptyKeyByChart[chartName]}"]`,
    );
    if (canvas) {
      canvas.hidden = true;
    }
    if (emptyState) {
      emptyState.hidden = false;
      emptyState.textContent = message;
      emptyState.setAttribute("role", "alert");
    }
  };

  let data;
  try {
    data = JSON.parse(dataElement.textContent);
  } catch (error) {
    console.error("Dashboard chart data could not be read:", error);
    for (const [chartId] of canvases) {
      showError(chartId, "Chart data could not be read; the database summary is still available.");
    }
    return;
  }

  if (!data.total_trees) {
    return;
  }
  if (!window.Chart) {
    console.error("Chart.js did not load; dashboard charts are unavailable.");
    for (const [chartId] of canvases) {
      showError(chartId, "Charts could not load. The summary counts and tables are still available.");
    }
    return;
  }

  const colors = [
    "#356b52",
    "#748e76",
    "#9bae95",
    "#547888",
    "#b9853f",
    "#6c7f71",
    "#7893a0",
    "#c4955b",
    "#446c5b",
    "#a8b899",
  ];
  Chart.defaults.color = "#68756e";
  Chart.defaults.font.family =
    '"DM Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';

  const createBarChart = (chartId, labels, values, label) => {
    const canvas = document.getElementById(chartId);
    if (!canvas || !labels.length) {
      showError(chartId, "No grouped records are available for this chart.");
      return;
    }
    try {
      new Chart(canvas, {
        type: "bar",
        data: {
          labels,
          datasets: [
            {
              label,
              data: values,
              backgroundColor: colors[0],
              hoverBackgroundColor: colors[1],
              borderRadius: 5,
              maxBarThickness: 22,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (context) => ` ${context.parsed.x} ${label.toLowerCase()}`,
              },
            },
          },
          scales: {
            x: {
              beginAtZero: true,
              ticks: { precision: 0 },
              grid: { color: "rgba(37, 49, 44, 0.07)" },
            },
            y: {
              grid: { display: false },
            },
          },
        },
      });
    } catch (error) {
      console.error(`Dashboard chart ${chartId} could not be rendered:`, error);
      showError(chartId, "This chart could not be rendered. The summary data remains available.");
    }
  };

  createBarChart(
    "species-distribution-chart",
    data.species.labels,
    data.species.counts,
    "Trees",
  );
  createBarChart(
    "area-population-chart",
    data.areas.labels,
    data.areas.counts,
    "Trees",
  );

  const shareCanvas = document.getElementById("population-share-chart");
  if (!shareCanvas || !data.species.labels.length) {
    showError("population-share-chart", "No species population data is available yet.");
    return;
  }
  try {
    new Chart(shareCanvas, {
      type: "doughnut",
      data: {
        labels: data.species.labels,
        datasets: [
          {
            data: data.species.percentages,
            backgroundColor: colors,
            borderColor: "#ffffff",
            borderWidth: 2,
            hoverOffset: 5,
          },
        ],
      },
      options: {
        cutout: "62%",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "right",
            labels: { boxWidth: 10, boxHeight: 10, padding: 14 },
          },
          tooltip: {
            callbacks: {
              label: (context) =>
                ` ${context.label}: ${context.parsed.toFixed(1)}%`,
            },
          },
        },
      },
    });
  } catch (error) {
    console.error("Dashboard population share chart could not be rendered:", error);
    showError(
      "population-share-chart",
      "This chart could not be rendered. The summary data remains available.",
    );
  }
})();
