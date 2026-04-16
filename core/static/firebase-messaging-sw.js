importScripts('https://www.gstatic.com/firebasejs/9.23.0/firebase-app-compat.js');
importScripts('https://www.gstatic.com/firebasejs/9.23.0/firebase-messaging-compat.js');

const firebaseConfig = {
  apiKey: "AIzaSyAx7EGiyFiTCCC5OmpKAc3oqLUP88wN3bA",
  authDomain: "skincare-c1767.firebaseapp.com",
  projectId: "skincare-c1767",
  storageBucket: "skincare-c1767.firebasestorage.app",
  messagingSenderId: "694572202071",
  appId: "1:694572202071:web:4d1f7146bf4418da598b12"
};

firebase.initializeApp(firebaseConfig);
const messaging = firebase.messaging();

messaging.onBackgroundMessage(function(payload) {
  console.log('[firebase-messaging-sw.js] Received background message ', payload);
  const notificationTitle = payload.notification.title;
  const notificationOptions = {
    body: payload.notification.body,
    icon: '/static/favicon.png'
  };
  self.registration.showNotification(notificationTitle, notificationOptions);
});
