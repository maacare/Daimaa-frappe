# 📱 Rider App Integration Guide - Order Assignment System

**Prepared for:** Mobile App Development Team
**Date:** 2026-04-16
**Status:** Ready for Implementation

---

## 🎯 Overview

This guide explains how to integrate the new rider-based order assignment system into your React/Flutter mobile app. After this implementation, riders will:

1. ✅ Receive push notifications for new orders
2. ✅ Accept/Reject orders from within the app
3. ✅ View full order details with delivery address and items
4. ✅ Verify delivery with OTP
5. ✅ Mark orders as completed

---

## 📌 Prerequisites

- **API Access:** Your rider app must have Bearer token authentication
- **FCM Setup:** Firebase Cloud Messaging configured on your mobile app
- **Backend URL:** `http://localhost:8000` (or production server)

---

## 🔑 API Endpoints

All endpoints require `Authorization: Bearer {token}` header.

### Base URL
```
http://localhost:8000/api/method/sindhiapp.Rider.rider_order_assignment/
```

### API Routes

| Route | Method | Purpose |
|-------|--------|---------|
| `/alert_to_rider` | POST | Admin sends alert (NOT used in app) |
| `/respond_to_order` | POST | Rider accepts/rejects order |
| `/get_order_details` | GET | Fetch full order details |
| `/complete_order` | POST | Verify OTP & complete delivery |

---

## 🚀 Implementation Steps

### Step 1: Set Up FCM Listener

Listen for order assignment notifications from Firebase Cloud Messaging.

#### React Native Example:

```typescript
import messaging from '@react-native-firebase/messaging';
import { OrderAssignmentPopup } from './screens/OrderAssignmentPopup';

// Request notification permission
export async function requestNotificationPermission() {
  const authStatus = await messaging().requestPermission();
  return authStatus;
}

// Set up FCM listener for incoming order notifications
export function setupOrderNotificationListener() {

  // Listen for messages when app is in foreground
  messaging().onMessage(async (remoteMessage) => {
    console.log('Foreground notification received:', remoteMessage);

    // Check if this is an order assignment notification
    if (remoteMessage.data?.order_payload) {
      const orderPayload = JSON.parse(remoteMessage.data.order_payload);

      // Show order assignment popup
      showOrderAssignmentPopup(orderPayload);
    }
  });

  // Listen for notifications when app is in background
  messaging().onNotificationOpenedApp(async (remoteMessage) => {
    console.log('Notification opened app:', remoteMessage);

    if (remoteMessage.data?.order_payload) {
      const orderPayload = JSON.parse(remoteMessage.data.order_payload);
      navigateToOrderDetails(orderPayload);
    }
  });

  // Listen for initial notification (if app was closed)
  const initialNotification = await messaging().getInitialNotification();
  if (initialNotification?.data?.order_payload) {
    const orderPayload = JSON.parse(initialNotification.data.order_payload);
    navigateToOrderDetails(orderPayload);
  }
}
```

#### Flutter Example:

```dart
import 'package:firebase_messaging/firebase_messaging.dart';

Future<void> setupOrderNotifications() async {
  FirebaseMessaging messaging = FirebaseMessaging.instance;

  // Request permission
  NotificationSettings settings = await messaging.requestPermission(
    alert: true,
    announcement: false,
    badge: true,
    carryforward: true,
    criticalAlert: false,
    provisional: false,
    sound: true,
  );

  // Foreground notification handler
  FirebaseMessaging.onMessage.listen((RemoteMessage message) {
    if (message.data['order_payload'] != null) {
      var orderPayload = jsonDecode(message.data['order_payload']);
      _showOrderAssignmentBottomSheet(orderPayload);
    }
  });

  // Background notification handler
  FirebaseMessaging.onMessageOpenedApp.listen((RemoteMessage message) {
    if (message.data['order_payload'] != null) {
      var orderPayload = jsonDecode(message.data['order_payload']);
      navigateToOrderDetails(orderPayload);
    }
  });
}
```

---

### Step 2: Show Order Assignment Popup

When notification received, display accept/reject popup to rider.

#### React Native Component:

```typescript
import React, { useState } from 'react';
import {
  View, Text, TouchableOpacity, Modal, ScrollView, Alert,
  StyleSheet, ActivityIndicator
} from 'react-native';

interface OrderPayload {
  order_id: string;
  pickup_address: string;
  drop_address: string;
  amount: string;
  items: Array<{ product_name: string; quantity: number }>;
  distance: string;
  estimated_time: string;
}

export function OrderAssignmentPopup({ order, onClose }: Props) {
  const [loading, setLoading] = useState(false);
  const [riderId, setRiderId] = useState('RIDER-001'); // Get from stored user data

  const handleAccept = async () => {
    setLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/method/sindhiapp.Rider.rider_order_assignment.respond_to_order', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${authToken}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          order_id: order.order_id,
          rider_id: riderId,
          action: 'accept',
        }),
      });

      const data = await response.json();

      if (data.message.status) {
        // Store OTP
        const { delivery_otp } = data.message.data;
        await storeOTP(order.order_id, delivery_otp);

        Alert.alert('✅ Order Accepted!', `OTP: ${delivery_otp}`);

        // Navigate to order details
        navigation.navigate('OrderDetails', { order_id: order.order_id });
        onClose();
      } else {
        Alert.alert('❌ Error', data.message.message);
      }
    } catch (error) {
      Alert.alert('❌ Network Error', error.message);
    } finally {
      setLoading(false);
    }
  };

  const handleReject = async () => {
    setLoading(true);
    try {
      await fetch('http://localhost:8000/api/method/sindhiapp.Rider.rider_order_assignment.respond_to_order', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${authToken}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          order_id: order.order_id,
          rider_id: riderId,
          action: 'reject',
        }),
      });

      Alert.alert('✅', 'Order rejected. Will offer to other riders.');
      onClose();
    } catch (error) {
      Alert.alert('❌ Error', error.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal transparent visible={true} animationType="slide">
      <View style={styles.overlay}>
        <View style={styles.container}>
          <Text style={styles.title}>🎉 New Order Available!</Text>

          <ScrollView style={styles.detailsContainer}>
            <DetailRow label="Order ID" value={order.order_id} />
            <DetailRow label="Amount" value={`₹${order.amount}`} />
            <DetailRow label="Distance" value={order.distance} />
            <DetailRow label="Est. Time" value={order.estimated_time} />

            <Text style={styles.sectionTitle}>📍 Delivery Address</Text>
            <Text style={styles.addressText}>{order.drop_address}</Text>

            <Text style={styles.sectionTitle}>📦 Items</Text>
            {order.items.map((item, idx) => (
              <CartItem key={idx} item={item} />
            ))}
          </ScrollView>

          <View style={styles.buttonContainer}>
            <TouchableOpacity
              style={[styles.button, styles.rejectBtn]}
              onPress={handleReject}
              disabled={loading}
            >
              {loading ? (
                <ActivityIndicator color="#fff" />
              ) : (
                <Text style={styles.buttonText}>❌ Reject</Text>
              )}
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.button, styles.acceptBtn]}
              onPress={handleAccept}
              disabled={loading}
            >
              {loading ? (
                <ActivityIndicator color="#fff" />
              ) : (
                <Text style={styles.buttonText}>✅ Accept</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  container: {
    backgroundColor: '#fff',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    paddingVertical: 20,
    maxHeight: '80%',
  },
  title: {
    fontSize: 20,
    fontWeight: 'bold',
    textAlign: 'center',
    marginBottom: 15,
  },
  detailsContainer: {
    paddingHorizontal: 15,
    marginBottom: 15,
  },
  sectionTitle: {
    fontSize: 14,
    fontWeight: '600',
    marginTop: 12,
    marginBottom: 8,
    color: '#333',
  },
  addressText: {
    fontSize: 14,
    color: '#666',
    lineHeight: 20,
  },
  buttonContainer: {
    flexDirection: 'row',
    paddingHorizontal: 15,
    gap: 10,
    paddingBottom: 20,
  },
  button: {
    flex: 1,
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  acceptBtn: {
    backgroundColor: '#22c55e',
  },
  rejectBtn: {
    backgroundColor: '#ef4444',
  },
  buttonText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '600',
  },
});
```

---

### Step 3: Show Order Details After Accept

After rider accepts, fetch and display full order details.

```typescript
export async function fetchOrderDetails(orderId: string, token: string) {
  try {
    const response = await fetch(
      `http://localhost:8000/api/method/sindhiapp.Rider.rider_order_assignment.get_order_details?order_id=${orderId}`,
      {
        headers: { 'Authorization': `Bearer ${token}` },
      }
    );

    const data = await response.json();
    return data.message.data; // Contains full order details
  } catch (error) {
    console.error('Error fetching order:', error);
    throw error;
  }
}

// In OrderDetails screen
function OrderDetailsScreen({ route }) {
  const { order_id } = route.params;
  const [orderDetails, setOrderDetails] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadOrderDetails();
  }, []);

  async function loadOrderDetails() {
    try {
      const details = await fetchOrderDetails(order_id, authToken);
      setOrderDetails(details);
    } catch (error) {
      Alert.alert('Error', 'Failed to load order details');
    } finally {
      setLoading(false);
    }
  }

  if (loading) return <LoadingScreen />;

  return (
    <ScrollView style={styles.container}>
      <View style={styles.headerCard}>
        <Text style={styles.orderId}>Order: {orderDetails.order_id}</Text>
        <Text style={styles.amount}>Amount: ₹{orderDetails.total_amount}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>👤 Customer</Text>
        <DetailRow label="Name" value={orderDetails.customer_name} />
        <DetailRow label="Mobile" value={orderDetails.customer_mobile} />
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>📍 Delivery Address</Text>
        <Text style={styles.address}>{orderDetails.delivery_address}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>📦 Items</Text>
        {orderDetails.items.map((item, idx) => (
          <OrderItem key={idx} item={item} />
        ))}
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>🔐 Delivery OTP</Text>
        <Text style={styles.otp}>{orderDetails.delivery_otp}</Text>
      </View>

      <TouchableOpacity
        style={styles.completeButton}
        onPress={() => navigation.navigate('OTPEntry', { order_id })}
      >
        <Text style={styles.completeButtonText}>Proceed to Delivery</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}
```

---

### Step 4: Implement OTP Entry Screen

Create a screen for rider to enter OTP and complete delivery.

```typescript
function OTPEntryScreen({ route, navigation }) {
  const { order_id } = route.params;
  const [otp, setOtp] = useState('');
  const [loading, setLoading] = useState(false);
  const [riderId, setRiderId] = useState('RIDER-001');

  const completeOrder = async () => {
    if (otp.length !== 4) {
      Alert.alert('❌ Invalid OTP', 'OTP must be 4 digits');
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(
        'http://localhost:8000/api/method/sindhiapp.Rider.rider_order_assignment.complete_order',
        {
          method: 'POST',
          headers: {
            'Authorization': `Bearer ${authToken}`,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            order_id,
            rider_id: riderId,
            otp,
          }),
        }
      );

      const data = await response.json();

      if (data.message.status) {
        Alert.alert('✅ Success!', 'Order delivered successfully', [
          {
            text: 'OK',
            onPress: () => navigation.navigate('Home'),
          },
        ]);
      } else {
        Alert.alert('❌ Error', data.message.message);
      }
    } catch (error) {
      Alert.alert('❌ Network Error', error.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Enter Delivery OTP</Text>

      <TextInput
        style={styles.otpInput}
        placeholder="Enter 4-digit OTP"
        maxLength={4}
        keyboardType="numeric"
        value={otp}
        onChangeText={setOtp}
        textAlign="center"
      />

      <TouchableOpacity
        style={[styles.button, otp.length !== 4 && styles.buttonDisabled]}
        onPress={completeOrder}
        disabled={loading || otp.length !== 4}
      >
        {loading ? (
          <ActivityIndicator color="#fff" />
        ) : (
          <Text style={styles.buttonText}>Confirm Delivery</Text>
        )}
      </TouchableOpacity>
    </View>
  );
}
```

---

### Step 5: Error Handling

Implement robust error handling for common scenarios.

```typescript
interface ApiError {
  message: string;
  status: boolean;
  error_type: string;
}

function handleOrderError(error: ApiError) {
  switch (error.error_type) {
    case 'ORDER_ALREADY_ASSIGNED':
      return {
        title: '⏱️ Order Taken',
        message: 'Another rider accepted this order. Try next one.',
        action: 'close_dialog',
      };

    case 'INVALID_ORDER_STATE':
      return {
        title: '❌ Invalid Status',
        message: 'This order is no longer available.',
        action: 'close_dialog',
      };

    case 'INVALID_OTP':
      return {
        title: '❌ Wrong OTP',
        message: 'The OTP you entered is incorrect. Please try again.',
        action: 'retry_otp',
      };

    case 'UNAUTHORIZED_RIDER':
      return {
        title: '❌ Unauthorized',
        message: 'This order is not assigned to you.',
        action: 'go_home',
      };

    case 'SERVER_ERROR':
      return {
        title: '⚠️ Server Error',
        message: 'Server error. Please try again later.',
        action: 'retry',
      };

    default:
      return {
        title: '❌ Error',
        message: error.message,
        action: 'retry',
      };
  }
}

// Usage in component
async function handleResponse(response: ApiError) {
  const errorInfo = handleOrderError(response);
  Alert.alert(errorInfo.title, errorInfo.message, [{
    text: 'OK',
    onPress: () => {
      switch (errorInfo.action) {
        case 'close_dialog':
          navigation.goBack();
          break;
        case 'retry_otp':
          setOtp('');
          break;
        case 'go_home':
          navigation.navigate('Home');
          break;
      }
    },
  }]);
}
```

---

## 🔑 Key Points for App Implementation

1. **Always Include Authorization Header**
   ```typescript
   headers: { 'Authorization': `Bearer ${token}` }
   ```

2. **Handle Race Conditions**
   ```typescript
   // If you get ORDER_ALREADY_ASSIGNED, another rider won
   // Auto-close popup and retry next order
   ```

3. **Store OTP Securely After Accept**
   ```typescript
   await SecureStore.setItem('order_otp_' + orderId, otp);
   ```

4. **Implement Retry Logic**
   ```typescript
   // For network errors, implement exponential backoff
   ```

5. **Test with cURL First**
   ```bash
   # Use the provided cURL commands to test API
   # before integrating into app
   ```

---

## 📋 Testing Checklist

- [ ] FCM listener receives order notifications
- [ ] Accept button sends correct API request
- [ ] Reject button logs rejection
- [ ] Order details load after accept
- [ ] OTP entry screen works
- [ ] Complete order verifies OTP
- [ ] Error messages display correctly
- [ ] Rider info persists across screens
- [ ] Network retry works
- [ ] App handles SERVER_ERROR gracefully

---

## 🐛 Debugging Tips

1. **Enable API Logging:**
   ```typescript
   // Before API call
   console.log('Request:', { order_id, rider_id, action });
   // After response
   console.log('Response:', data);
   ```

2. **Check FCM Token:**
   ```typescript
   import messaging from '@react-native-firebase/messaging';
   const token = await messaging().getToken();
   console.log('FCM Token:', token);
   ```

3. **Simulate Delayed Network:**
   ```typescript
   // In Chrome DevTools > Network > Throttle
   // Set to "Slow 3G" for testing fallback UI
   ```

---

## 📞 Support Resources

- **API Documentation:** `/sindhiapp/rider/RIDER_ORDER_ASSIGNMENT_API.md`
- **Backend Error Logs:** Frappe > Tools > Error Log
- **FCM Debugging:** Firebase Console > Cloud Messaging
- **Dev Team Slack:** @backend-team

