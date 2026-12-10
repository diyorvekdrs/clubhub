// Check-in page: read the QR ticket with the phone/laptop camera.
// jsQR (loaded from jsDelivr) finds the QR in each video frame; when it finds
// one, we put the code in the form and submit it, the same as typing it.
// The camera only works on HTTPS or localhost (browser rule).
const scanBtn = document.getElementById("scan-btn");
if (scanBtn) {
  const video = document.getElementById("scan-video");
  const msg = document.getElementById("scan-msg");
  const form = document.getElementById("checkin-form");
  const input = form.querySelector('[name="code"]');
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  let stream = null;

  async function start() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      msg.textContent = "This browser cannot use the camera here. Type the code instead.";
      return;
    }
    try {
      // "environment" = back camera on phones
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    } catch (err) {
      sessionStorage.removeItem("scanning");
      msg.textContent = "Camera not available or permission denied. Type the code instead.";
      return;
    }
    video.srcObject = stream;
    video.hidden = false;
    await video.play();
    sessionStorage.setItem("scanning", "1");
    scanBtn.textContent = "Stop camera";
    msg.textContent = "Point the camera at the QR ticket.";
    requestAnimationFrame(scanFrame);
  }

  function stopCamera() {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null;
    video.hidden = true;
  }

  function scanFrame() {
    if (!stream) return;
    if (video.readyState >= video.HAVE_CURRENT_DATA) {
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      ctx.drawImage(video, 0, 0);
      const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const qr = jsQR(image.data, image.width, image.height);
      // Skip the ticket we just sent: after the page reloads it is often still in front of the camera
      if (qr && qr.data !== sessionStorage.getItem("lastCode")) {
        sessionStorage.setItem("lastCode", qr.data);
        input.value = qr.data;
        stopCamera();
        form.submit();      // "scanning" stays set, so the camera starts again after the page reloads
        return;
      }
    }
    requestAnimationFrame(scanFrame);
  }

  scanBtn.addEventListener("click", () => {
    if (stream) {
      stopCamera();
      sessionStorage.removeItem("scanning");
      sessionStorage.removeItem("lastCode");
      scanBtn.textContent = "Scan with camera";
      msg.textContent = "";
    } else {
      start();
    }
  });

  // Keep scanning ticket after ticket at the door; wait 2 s so the result can be read
  if (sessionStorage.getItem("scanning")) {
    msg.textContent = "Next ticket in a moment…";
    setTimeout(start, 2000);
  }
}
