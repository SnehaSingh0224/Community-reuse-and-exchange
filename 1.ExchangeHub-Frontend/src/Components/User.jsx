import "./User.css";
import api from "../api";
import { useCallback, useEffect, useState } from "react";

const listingUploadsEnabled = import.meta.env.VITE_MARKETPLACE_IMAGES_ENABLED === "true";

const User = () => {
  const username = localStorage.getItem("username");

  const [user, setUser] = useState(null);
  const [section, setSection] = useState("profile");

  const [items, setItems] = useState([]);
  const [myItems, setMyItems] = useState([]);
  const [requests, setRequests] = useState([]);

  const [itemName, setItemName] = useState("");
  const [description, setDescription] = useState("");
  const [itemPrice, setItemPrice] = useState("");
  const [listingType, setListingType] = useState("sale");
  const [lateFeePerDay, setLateFeePerDay] = useState("");
  const [selectedImage, setSelectedImage] = useState(null);
  const [selectedImagePreview, setSelectedImagePreview] = useState("");
  const [imageCheckStatus, setImageCheckStatus] = useState("");
  const [imageCheckState, setImageCheckState] = useState("");
  const [addingItem, setAddingItem] = useState(false);
  const [requestedItems, setRequestedItems] = useState([]);
  const [rentalDurations, setRentalDurations] = useState({});
  const [chatConversations, setChatConversations] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);
  const [chatDraft, setChatDraft] = useState("");
  const [sendingMessage, setSendingMessage] = useState(false);
  const [editingProfile, setEditingProfile] = useState(false);
  const [profileForm, setProfileForm] = useState({ email: "", mobile: "", address: "" });
  const [selectedProfileImage, setSelectedProfileImage] = useState(null);
  const [profilePreview, setProfilePreview] = useState("");

  useEffect(() => {
    if (!selectedImage) {
      setSelectedImagePreview("");
      return;
    }
    const previewUrl = URL.createObjectURL(selectedImage);
    setSelectedImagePreview(previewUrl);
    return () => URL.revokeObjectURL(previewUrl);
  }, [selectedImage]);

  const imageSource = (path) =>
    path?.startsWith("http") ? path : path ? `${import.meta.env.VITE_API_URL || ""}${path}` : "";
  const formatListingPrice = (item) => {
    const price = Number(item.price || 0).toFixed(2);
    return item.listing_type === "rent" ? `₹${price} / day` : `₹${price}`;
  };
  const formatRequestTotal = (request) => {
    const amount = Number(request.total_price ?? request.price ?? 0).toFixed(2);
    return request.listing_type === "rent"
      ? `₹${amount} for ${request.rental_days} days`
      : `₹${amount}`;
  };
  const formatReturnStatus = (request) => {
    if (request.listing_type !== "rent") return "Not applicable";
    if (request.status !== "approved") return "Starts after approval";
    if (request.returned_at) {
      return request.late_days > 0
        ? `Returned ${new Date(request.returned_at).toLocaleString()} · ${request.late_days} late day(s)`
        : `Returned ${new Date(request.returned_at).toLocaleString()} · On time`;
    }
    if (!request.due_at) return "Starts after approval";
    const due = new Date(request.due_at).toLocaleString();
    return request.late_days > 0 ? `Overdue ${request.late_days} day(s) · Due ${due}` : `Due ${due}`;
  };

  /* ================= LOAD USER PROFILE ================= */
  const loadUser = useCallback(async () => {
    if (!username) return;

    const res = await api.get(
      `/api/userdetails/?username=${username}`
    );
    setUser(res.data.user);
    setProfileForm({
      email: res.data.user.email || "",
      mobile: res.data.user.mobile || "",
      address: res.data.user.address || "",
    });
  }, [username]);

  const saveProfile = async (event) => {
    event.preventDefault();
    const formData = new FormData();
    formData.append("username", username);
    formData.append("email", profileForm.email);
    formData.append("mobile", profileForm.mobile);
    formData.append("address", profileForm.address);
    if (selectedProfileImage) {
      formData.append("profile_image", selectedProfileImage);
    }

    try {
      await api.post("/api/user/profile/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      await loadUser();
      setEditingProfile(false);
      setSelectedProfileImage(null);
      alert("Profile updated successfully");
    } catch (error) {
      alert(error.response?.data?.error || "Could not update profile");
    }
  };

  /* ================= LOAD ALL ITEMS (EXCEPT MINE) ================= */
  const loadItems = useCallback(async () => {
  if (!username) return;

  const res = await api.get(
    `/api/items/?username=${username}`
  );

  setItems(res.data.items || []);
}, [username]);
  /* ================= LOAD MY ITEMS ================= */
  const loadMyItems = useCallback(async () => {
    if (!username) return;

    const res = await api.get(
      `/api/user/my-items/?username=${username}`
    );
    setMyItems(res.data.items || []);
  }, [username]);

  /* ================= LOAD REQUESTS (OWNER SIDE) ================= */
  const loadRequests = useCallback(async () => {
    const res = await api.get(
      `/api/item-requests/?username=${username}`
    );
    setRequests(res.data.requests || []);
  }, [username]);

  /* ================= ADD ITEM ================= */
  const addItem = async () => {
    if (!listingUploadsEnabled) return;
    if (addingItem) return;
    if (!itemName || !description || !itemPrice) {
      alert("Item name, description, and price are required");
      return;
    }
    if (!selectedImage) {
      alert("Upload an item photo so it can be screened and checked against the item name");
      return;
    }
    if (listingType === "rent" && (!lateFeePerDay || Number(lateFeePerDay) <= 0)) {
      alert("Enter a positive late fee per overdue day");
      return;
    }

    const formData = new FormData();
    formData.append("username", username);
    formData.append("item_name", itemName);
    formData.append("description", description);
    formData.append("item_price", Number(itemPrice));
    formData.append("listing_type", listingType);
    formData.append("late_fee_per_day", listingType === "rent" ? Number(lateFeePerDay) : 0);
    if (selectedImage) {
      formData.append("image", selectedImage);
    }

    setAddingItem(true);
    setImageCheckStatus(selectedImage ? "Securely screening your photo before it can be published…" : "");
    setImageCheckState(selectedImage ? "checking" : "");
    try {
      await api.post("/api/add-item/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });

      setImageCheckStatus(
        "Photo matched the item name and passed prohibited-item screening. Automated checks can still miss items."
      );
      setImageCheckState("passed");
      alert("Item added successfully");
      setItemName("");
      setDescription("");
      setItemPrice("");
      setListingType("sale");
      setLateFeePerDay("");
      setSelectedImage(null);
      loadMyItems();
      loadItems();
    } catch (error) {
      const isNameMismatch = error.response?.data?.image_check === "name_mismatch";
      const screeningUnavailable =
        error.response?.data?.image_check === "screening_unavailable";
      const message = isNameMismatch
        ? "This photo does not appear to match the item name. Try a clearer photo or a more specific name."
        : error.response?.data?.error || "Could not add item";
      setImageCheckStatus(message);
      setImageCheckState(screeningUnavailable ? "warning" : "blocked");
    } finally {
      setAddingItem(false);
    }
  };

  /* ================= REQUEST ITEM ================= */
  const requestItem = async (item) => {
    const rentalDays = Number(rentalDurations[item.id]);
    if (item.listing_type === "rent" && (!Number.isInteger(rentalDays) || rentalDays < 1)) {
      alert("Enter the number of rental days");
      return;
    }

    try {
      await api.post("/api/request-item/", {
        username,
        item_id: item.id,
        ...(item.listing_type === "rent" ? { rental_days: rentalDays } : {}),
      });
      setRequestedItems((current) => current.some((request) => request.item_id === item.id)
        ? current
        : [...current, { item_id: item.id, status: "pending" }]);
      alert("Request sent to owner");
    } catch (error) {
      alert(error.response?.data?.error || "Could not send item request");
    }
  };

  /* ================= APPROVE / REJECT REQUEST ================= */
  const updateRequest = async (id, status) => {
    try {
      await api.post("/api/update-request/", {
        request_id: id,
        username,
        status,
      });
      await loadRequests();
    } catch (error) {
      alert(error.response?.data?.error || "Could not update item request");
    }
  };

  const updatePayment = async (requestId, action) => {
    try {
      await api.post("/api/update-payment/", {
        request_id: requestId,
        username,
        action,
      });
      await Promise.all([loadRequests(), loadRequestedItems()]);
    } catch (error) {
      alert(error.response?.data?.error || "Could not update payment status");
    }
  };

  const markRentalReturned = async (requestId) => {
    try {
      await api.post("/api/mark-rental-returned/", { request_id: requestId, username });
      await Promise.all([loadRequests(), loadRequestedItems()]);
    } catch (error) {
      alert(error.response?.data?.error || "Could not record the rental return");
    }
  };

  const updateLateFee = async (requestId, action) => {
    try {
      await api.post("/api/update-late-fee/", { request_id: requestId, username, action });
      await Promise.all([loadRequests(), loadRequestedItems()]);
    } catch (error) {
      alert(error.response?.data?.error || "Could not update the late-fee status");
    }
  };

  const loadRequestedItems = useCallback(async () => {
  if (!username) return;

  const res = await api.get(
    `/api/user/requested-items/?username=${username}`
  );

  setRequestedItems(res.data.items || []);
}, [username]);

  const loadChatConversations = async () => {
    if (!username) return;
    const res = await api.get("/api/chat/", { params: { username } });
    setChatConversations(res.data.conversations || []);
  };

  const loadChatMessages = async (requestId) => {
    if (!username || !requestId) return;
    const res = await api.get("/api/chat/messages/", {
      params: { username, request_id: requestId },
    });
    setChatMessages(res.data.messages || []);
  };

  const sendChatMessage = async (event) => {
    event.preventDefault();
    const message = chatDraft.trim();
    if (!message || !activeChatId || sendingMessage) return;

    setSendingMessage(true);
    try {
      await api.post("/api/chat/messages/", {
        username,
        request_id: activeChatId,
        message,
      });
      setChatDraft("");
      await Promise.all([loadChatMessages(activeChatId), loadChatConversations()]);
    } catch (error) {
      alert(error.response?.data?.error || "Could not send message");
    } finally {
      setSendingMessage(false);
    }
  };

const hasRequested = (itemId) => {
  return requestedItems.some(r => r.item_id === itemId);
};


  useEffect(() => {
    loadUser();
    loadItems();
    loadMyItems();
    loadRequests();
    loadRequestedItems(); 
  }, [loadUser, loadItems, loadMyItems, loadRequests, loadRequestedItems]);

  useEffect(() => {
    if (section !== "chat" || !username) return;

    let cancelled = false;
    api.get("/api/chat/", { params: { username } })
      .then((res) => {
        if (!cancelled) setChatConversations(res.data.conversations || []);
      })
      .catch(() => {
        if (!cancelled) setChatConversations([]);
      });

    return () => {
      cancelled = true;
    };
  }, [section, username]);

  useEffect(() => {
    if (section !== "chat" || !activeChatId) return;

    let cancelled = false;
    const refreshMessages = async () => {
      try {
        const res = await api.get("/api/chat/messages/", {
          params: { username, request_id: activeChatId },
        });
        if (!cancelled) setChatMessages(res.data.messages || []);
      } catch {
        if (!cancelled) setChatMessages([]);
      }
    };

    refreshMessages();
    const intervalId = window.setInterval(refreshMessages, 5000);
    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [section, activeChatId, username]);

  useEffect(() => {
    if (!selectedProfileImage) {
      setProfilePreview("");
      return;
    }

    const previewUrl = URL.createObjectURL(selectedProfileImage);
    setProfilePreview(previewUrl);
    return () => URL.revokeObjectURL(previewUrl);
  }, [selectedProfileImage]);

  const summaryStats = [
    { label: "Available Items", value: items.length },
    { label: "My Listings", value: myItems.length },
    { label: "Pending Requests", value: requests.filter((r) => r.status === "pending").length },
    { label: "Approved Requests", value: requestedItems.filter((r) => r.status === "approved").length },
  ];

  return (
    <>
      <main>
        <div className="user-layout">
          <aside className="user-sidebar">
            <div className="sidebar-profile">
              <span className="sidebar-badge">Member</span>
              <h3>{user?.username || "User"}</h3>
            </div>

            <button
              className={section === "profile" ? "active" : ""}
              onClick={() => setSection("profile")}
            >
              My Profile
            </button>

            <button
              className={section === "add" ? "active" : ""}
              onClick={() => setSection("add")}
            >
              Add Item
            </button>

            <button
              className={section === "items" ? "active" : ""}
              onClick={() => setSection("items")}
            >
              Browse Items
            </button>

            <button
              className={section === "myitems" ? "active" : ""}
              onClick={() => {
                setSection("myitems");
                loadRequests();
              }}
            >
              My Items
            </button>
            <button
              className={section === "requested" ? "active" : ""}
              onClick={() => {
                setSection("requested");
                loadRequestedItems();
              }}
            >
              Requested Items
            </button>
            <button
              className={section === "chat" ? "active" : ""}
              onClick={() => setSection("chat")}
            >
              Chat ({chatConversations.length})
            </button>
          </aside>

          <section className="user-content">
            <div className="user-page-heading">
              <p className="eyebrow">Your community marketplace</p>
              <h1>Reuse &amp; Exchange Hub</h1>
            </div>
            {section === "profile" && user && (
              <div className="user-hero">
                <div className="hero-copy">
                  <p className="eyebrow">Welcome back</p>
                  <h2>{user.username}</h2>
                  <p>Keep sharing, tracking, and exchanging useful items with your community.</p>
                </div>
                <button className="primary-action" onClick={() => setSection("add")}>Add a new item</button>
              </div>
            )}

            {section === "profile" && user && (
              <div className="user-metrics">
                {summaryStats.map((stat) => (
                  <div className="metric-card" key={stat.label}>
                    <span>{stat.label}</span>
                    <strong>{stat.value}</strong>
                  </div>
                ))}
              </div>
            )}

            {section === "profile" && user && (
              <div className="user-box profile-box">
                <div className="profile-title-row">
                  <div className="profile-avatar">
                    {profilePreview || user.profile_image ? (
                      <img src={profilePreview || imageSource(user.profile_image)} alt={`${user.username}'s profile`} />
                    ) : (
                      <span>{user.username.charAt(0).toUpperCase()}</span>
                    )}
                  </div>
                  <div className="profile-title-copy">
                    <h2>My Profile</h2>
                    <p>{listingUploadsEnabled ? "Manage your neighbourhood details and profile photo." : "Manage your neighbourhood details."}</p>
                  </div>
                  {!editingProfile && (
                    <button className="profile-edit-btn" onClick={() => setEditingProfile(true)}>
                      Edit Profile
                    </button>
                  )}
                </div>

                {editingProfile ? (
                  <form className="profile-edit-form" onSubmit={saveProfile}>
                    <label>
                      Email
                      <input
                        type="email"
                        value={profileForm.email}
                        readOnly
                        aria-describedby="verified-contact-help"
                      />
                    </label>
                    <label>
                      Optional contact number
                      <input
                        type="tel"
                        value={profileForm.mobile}
                        autoComplete="tel"
                        placeholder="+91 98765 43210"
                        onChange={(event) => setProfileForm({ ...profileForm, mobile: event.target.value })}
                        aria-describedby="verified-contact-help"
                      />
                    </label>
                    <p id="verified-contact-help" className="verified-contact-help">No SMS verification is used. This number is shared with an exchange partner only after a request is approved.</p>
                    <label>
                      Address
                      <textarea
                        value={profileForm.address}
                        onChange={(event) => setProfileForm({ ...profileForm, address: event.target.value })}
                        required
                      />
                    </label>
                    <label>
                      Profile photo
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        disabled={!listingUploadsEnabled}
                        onChange={(event) => setSelectedProfileImage(event.target.files?.[0] || null)}
                      />
                      <span className="profile-photo-hint">{listingUploadsEnabled ? "JPG, PNG or WebP, up to 5 MB" : "Profile photo uploads are paused until cloud storage is enabled."}</span>
                    </label>
                    {profilePreview && (
                      <img src={profilePreview} alt="Profile photo preview" className="profile-photo-preview" />
                    )}
                    <div className="profile-form-actions">
                      <button type="submit" className="submit-btn">Save Profile</button>
                      <button
                        type="button"
                        className="profile-cancel-btn"
                        onClick={() => {
                          setEditingProfile(false);
                          setSelectedProfileImage(null);
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                ) : (
                  <table className="user-table">
                    <tbody>
                      <tr><th>Username</th><td>{user.username}</td></tr>
                      <tr><th>Email</th><td>{user.email}</td></tr>
                      <tr><th>Optional contact</th><td>{user.mobile || "Not provided"}</td></tr>
                      <tr><th>Address</th><td>{user.address}</td></tr>
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {section === "add" && (
              <div className="user-box form-box">
                <h2>Add Item</h2>
                <p className="image-screening-note">
                  <span className="screening-shield" aria-hidden="true">✓</span>
                  {listingUploadsEnabled
                    ? "Every photo is checked before it can be published. Screening looks for drugs, tobacco and nicotine, weapons, alcohol, and counterfeit goods, and checks that the photo matches your item name. Checks can make mistakes, so only photograph the item and leave out faces, addresses, and personal details."
                    : "Listings are paused until cloud image storage and prohibited-item screening are enabled. Photos and listing details are not being collected yet."}
                </p>

                <input
                  type="text"
                  placeholder="Item Name"
                  value={itemName}
                  onChange={(e) => setItemName(e.target.value)}
                  disabled={!listingUploadsEnabled}
                />

                <textarea
                  placeholder="Item Description"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  disabled={!listingUploadsEnabled}
                />

                <label className="listing-type-field">
                  Listing type
                  <select value={listingType} onChange={(event) => setListingType(event.target.value)} disabled={!listingUploadsEnabled}>
                    <option value="sale">Offer for sale</option>
                    <option value="rent">Offer for rent</option>
                  </select>
                </label>

                {listingType === "rent" && (
                  <label className="rental-fee-field">
                    Late fee per overdue day (₹)
                    <input
                      type="number"
                      min="0.01"
                      step="0.01"
                      value={lateFeePerDay}
                      onChange={(event) => setLateFeePerDay(event.target.value)}
                      required
                      disabled={!listingUploadsEnabled}
                    />
                    <span>The rental period starts when you approve a request. Each started overdue day incurs this fee.</span>
                  </label>
                )}

                <input
                  type="number"
                  min="0"
                  step="0.01"
                  aria-label={listingType === "rent" ? "Rental price per day" : "Sale price"}
                  placeholder={listingType === "rent" ? "Rental price per day" : "Sale price"}
                  value={itemPrice}
                  onChange={(e) => setItemPrice(e.target.value)}
                  disabled={!listingUploadsEnabled}
                />

                <label className="listing-photo-label" htmlFor="item-photo-upload">
                  <span className="photo-upload-icon" aria-hidden="true">＋</span>
                  <span><strong>{selectedImage ? "Choose a different photo" : "Choose an item photo"}</strong><small>JPG, PNG, or WebP · up to 10 MB</small></span>
                  <input
                    id="item-photo-upload"
                    className="listing-photo-input"
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    required
                    disabled={!listingUploadsEnabled || addingItem}
                    onChange={(event) => {
                      const file = event.target.files?.[0] || null;
                      setImageCheckStatus("");
                      setImageCheckState("");
                      if (file && file.size > 10 * 1024 * 1024) {
                        setSelectedImage(null);
                        setImageCheckStatus("Photos must be 10 MB or smaller. Choose a smaller image and try again.");
                        setImageCheckState("blocked");
                        event.target.value = "";
                        return;
                      }
                      setSelectedImage(file);
                    }}
                  />
                </label>

                {selectedImage && (
                  <div className="selected-image-card">
                    <img src={selectedImagePreview} alt={`Preview of ${itemName || "selected item"}`} className="selected-image-preview" />
                    <span><strong>{selectedImage.name}</strong><small>{(selectedImage.size / (1024 * 1024)).toFixed(1)} MB · screening runs when you add the item</small></span>
                  </div>
                )}
                {imageCheckStatus && (
                  <p className={`image-check-status ${imageCheckState}`} role={imageCheckState === "blocked" ? "alert" : "status"} aria-live="polite">
                    {imageCheckStatus}
                  </p>
                )}

                <button className="submit-btn" onClick={addItem} disabled={addingItem || !listingUploadsEnabled}>
                  {addingItem ? "Checking photo..." : listingUploadsEnabled ? "Add Item" : "Listings unavailable"}
                </button>
              </div>
            )}

            {section === "items" && (
              <div className="user-box table-box">
                <h2>Available Items</h2>

                <div className="table-wrap">
                  <table className="user-table">
                    <thead>
                      <tr>
                        <th>Image</th>
                        <th>Item</th>
                        <th>Description</th>
                        <th>Listing terms</th>
                        <th>Posted By</th>
                        <th>Action</th>
                      </tr>
                    </thead>

                    <tbody>
                      {items.map((i, idx) => (
                        <tr key={idx}>
                          <td>
                            {i.image_url ? (
                              <img
                                src={imageSource(i.image_url)}
                                alt={i.item_name}
                                className="item-thumb"
                              />
                            ) : (
                              <div className="thumb-placeholder">No image</div>
                            )}
                          </td>
                          <td>{i.item_name}</td>
                          <td>{i.description}</td>
                          <td><span className={`price-tag ${i.listing_type === "rent" ? "rental-price-tag" : ""}`}>
                            {i.listing_type === "rent" ? "Rent · " : "Sale · "}{formatListingPrice(i)}
                            {i.listing_type === "rent" && ` · Late fee ₹${Number(i.late_fee_per_day || 0).toFixed(2)} per started overdue day`}
                          </span></td>
                          <td>{i.username}</td>
                          <td>
                            {i.listing_type === "rent" && (
                              <label className="rental-days-control">
                                Days
                                <input
                                  type="number"
                                  min="1"
                                  step="1"
                                  aria-label={`Rental days for ${i.item_name}`}
                                  value={rentalDurations[i.id] || ""}
                                  onChange={(event) => setRentalDurations({ ...rentalDurations, [i.id]: event.target.value })}
                                />
                              </label>
                            )}
                            <button
                              className="submit-btn"
                              disabled={hasRequested(i.id)}
                              onClick={() => requestItem(i)}
                            >
                              {hasRequested(i.id) ? "Requested" : "Request"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {section === "myitems" && (
              <div className="user-box table-box">
                <h2>My Items</h2>

                <div className="table-wrap">
                  <table className="user-table">
                    <thead>
                      <tr>
                        <th>Image</th>
                        <th>Item</th>
                        <th>Description</th>
                        <th>Listing terms</th>
                        <th>Status</th>
                      </tr>
                    </thead>

                    <tbody>
                      {myItems.map((i, idx) => (
                        <tr key={idx}>
                          <td>
                            {i.image_url ? (
                              <img
                                src={imageSource(i.image_url)}
                                alt={i.item_name}
                                className="item-thumb"
                              />
                            ) : (
                              <div className="thumb-placeholder">No image</div>
                            )}
                          </td>
                          <td>{i.item_name}</td>
                          <td>{i.description}</td>
                          <td><span className="price-tag">{formatListingPrice(i)}</span></td>
                          <td><span className="status-badge">{i.status}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <h3 className="section-subtitle">Item Requests</h3>

                <div className="table-wrap">
                  <table className="user-table">
                    <thead>
                      <tr>
                        <th>Item</th>
                        <th>Rental duration</th>
                        <th>Amount</th>
                        <th>Requester</th>
                        <th>Status</th>
                        <th>Return</th>
                        <th>Late fee</th>
                        <th>Payment</th>
                        <th>Action</th>
                      </tr>
                    </thead>

                    <tbody>
                      {requests.map((r, i) => (
                        <tr key={i}>
                          <td>{r.item_name}</td>
                          <td>{r.listing_type === "rent" ? `${r.rental_days} day(s) requested` : "Sale"}</td>
                          <td>{formatRequestTotal(r)}</td>
                          <td>{r.requester}</td>
                          <td><span className="status-badge">{r.status}</span></td>
                          <td>
                            {formatReturnStatus(r)}
                            {r.listing_type === "rent" && r.status === "approved" && !r.returned_at && (
                              <button className="secondary-btn rental-return-btn" onClick={() => markRentalReturned(r.id)}>
                                Mark returned
                              </button>
                            )}
                          </td>
                          <td>
                            {r.late_fee_amount > 0 ? (
                              <div className="payment-actions">
                                <span className={`payment-status ${r.late_fee_status || "unpaid"}`}>
                                  ₹{Number(r.late_fee_amount).toFixed(2)} · {r.returned_at ? (r.late_fee_status || "unpaid") : "accruing"}
                                </span>
                                {r.returned_at && r.late_fee_status === "paid" && (
                                  <button className="secondary-btn" onClick={() => updateLateFee(r.id, "received")}>
                                    Confirm fee received
                                  </button>
                                )}
                              </div>
                            ) : "—"}
                          </td>
                          <td><span className={`payment-status ${r.payment_status || "unpaid"}`}>{r.payment_status || "unpaid"}</span></td>
                          <td>
                            {r.status === "pending" && (
                              <div className="inline-actions">
                                <button className="secondary-btn" onClick={() => updateRequest(r.id, "approved")}>
                                  Approve
                                </button>
                                <button className="danger-btn" onClick={() => updateRequest(r.id, "rejected")}>
                                  Reject
                                </button>
                              </div>
                            )}
                            {r.status === "approved" && r.payment_status === "paid" && (
                              <button className="secondary-btn" onClick={() => updatePayment(r.id, "received")}>
                                Confirm received
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {section === "requested" && (
              <div className="user-box table-box">
                <h2>My Requested Items</h2>

                <div className="table-wrap">
                  <table className="user-table">
                    <thead>
                      <tr>
                        <th>Item</th>
                        <th>Rental duration</th>
                        <th>Amount</th>
                        <th>Owner</th>
                        <th>Status</th>
                        <th>Return</th>
                        <th>Late fee</th>
                        <th>Payment</th>
                        <th>Contact</th>
                      </tr>
                    </thead>
                    <tbody>
                      {requestedItems.map((r, i) => (
                        <tr key={i}>
                          <td>{r.item_name}</td>
                          <td>{r.listing_type === "rent" ? `${r.rental_days} day(s) requested` : "Sale"}</td>
                          <td>{formatRequestTotal(r)}</td>
                          <td>{r.owner}</td>
                          <td><span className="status-badge">{r.status}</span></td>
                          <td>{formatReturnStatus(r)}</td>
                          <td>
                            {r.late_fee_amount > 0 ? (
                              <div className="payment-actions">
                                <span className={`payment-status ${r.late_fee_status || "unpaid"}`}>
                                  ₹{Number(r.late_fee_amount).toFixed(2)} · {r.returned_at ? (r.late_fee_status || "unpaid") : "accruing"}
                                </span>
                                {r.returned_at && r.late_fee_status === "unpaid" && (
                                  <button className="secondary-btn" onClick={() => updateLateFee(r.request_id, "paid")}>
                                    I&apos;ve paid late fee
                                  </button>
                                )}
                              </div>
                            ) : "—"}
                          </td>
                          <td>
                            {r.status === "approved" ? (
                              <div className="payment-actions">
                                <span className={`payment-status ${r.payment_status || "unpaid"}`}>
                                  {r.payment_status || "unpaid"}
                                </span>
                                {(!r.payment_status || r.payment_status === "unpaid") && (
                                  <button className="secondary-btn" onClick={() => updatePayment(r.request_id, "paid")}>
                                    I&apos;ve paid
                                  </button>
                                )}
                              </div>
                            ) : "Not available"}
                          </td>
                          <td>
                            {r.status === "approved" ? (
                              <>
                                <span>Arrange payment directly with the owner; payments are not processed here.</span>
                                <br />
                                📞 {r.owner_mobile}
                                <br />
                                📍 {r.owner_address}
                              </>
                            ) : (
                              "Not available"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {section === "chat" && (
              <div className="user-box table-box chat-box">
                <div className="chat-heading">
                  <div>
                    <h2>Exchange Chat</h2>
                    <p>Chat is available for requests approved by the item owner.</p>
                  </div>
                  <button className="secondary-btn" onClick={loadChatConversations} aria-label="Refresh conversations">
                    Refresh
                  </button>
                </div>
                <div className="chat-layout">
                  <nav className="chat-conversations" aria-label="Approved item conversations">
                    {chatConversations.length ? chatConversations.map((conversation) => (
                      <button
                        className={`chat-conversation ${activeChatId === conversation.request_id ? "selected" : ""}`}
                        key={conversation.request_id}
                        onClick={() => {
                          setActiveChatId(conversation.request_id);
                          setChatMessages([]);
                        }}
                      >
                        <strong>{conversation.item_name}</strong>
                        <span>with {conversation.other_user}</span>
                        <small>{conversation.latest_message || "Start the conversation"}</small>
                      </button>
                    )) : (
                      <p className="chat-empty-list">No approved exchanges yet.</p>
                    )}
                  </nav>

                  <section className="chat-thread" aria-label="Conversation">
                    {activeChatId ? (
                      <>
                        <div className="chat-message-list" aria-live="polite">
                          {chatMessages.length ? chatMessages.map((message) => (
                            <article className={`chat-message ${message.sender === username ? "mine" : "theirs"}`} key={message.id}>
                              <span>{message.sender}</span>
                              <p>{message.message}</p>
                              <time>{new Date(`${message.created_at}Z`).toLocaleString()}</time>
                            </article>
                          )) : <p className="chat-thread-empty">No messages yet. Say hello to arrange the exchange.</p>}
                        </div>
                        <form className="chat-compose" onSubmit={sendChatMessage}>
                          <textarea
                            aria-label="Message"
                            maxLength={2000}
                            placeholder="Write a message..."
                            value={chatDraft}
                            onChange={(event) => setChatDraft(event.target.value)}
                          />
                          <button className="submit-btn" type="submit" disabled={!chatDraft.trim() || sendingMessage}>
                            {sendingMessage ? "Sending..." : "Send"}
                          </button>
                        </form>
                      </>
                    ) : (
                      <p className="chat-thread-empty">Choose an approved exchange to open its chat.</p>
                    )}
                  </section>
                </div>
              </div>
            )}
          </section>
        </div>
      </main>

    </>
  );
};

export default User;
