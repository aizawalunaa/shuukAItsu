// Chạy trước khi vẽ, để vỏ không nháy từ sáng sang tối. Sau đó Python báo mỗi khi đổi.
for (const [name, value] of new URLSearchParams(location.search)) {
  if (name === "mode" || name === "motion") document.documentElement.dataset[name] = value;
}
