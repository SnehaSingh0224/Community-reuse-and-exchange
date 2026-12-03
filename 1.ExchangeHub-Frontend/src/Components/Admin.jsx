import "./Admin.css";
import axios from "axios";
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

const Admin = () => {
  const [activeSection, setActiveSection] = useState("dashboard");

  const imageSource = (path) =>
    path?.startsWith("http") ? path : path ? `${window.location.origin}${path}` : "";

  const [users, setUsers] = useState([]);
  const [items, setItems] = useState([]);
  const [chatConversations, setChatConversations] = useState([]);
  const [selectedChat, setSelectedChat] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);
  const [chatError, setChatError] = useState("");
  const [loadingChats, setLoadingChats] = useState(false);
  const adminChatToken = localStorage.getItem("adminChatToken");

  /* ================= LOAD USERS ================= */
  const loadUsers = async () => {
    try {
      const res = await axios.get(
        "/api/admin/"
      );
      setUsers(res.data.users || []);
    } catch (err) {
      console.error("User load error", err);
    }
  };

  /* ================= APPROVE USER ================= */
  const approveUser = async (username) => {
    try {
      await axios.post(
        "/api/approve/",
        { username }
      );
      alert("User approved successfully");
      loadUsers();
    } catch (err) {
      console.error("Approve error", err);
    }
  };

  /* ================= LOAD ITEMS ================= */
  const loadItems = async () => {
    try {
      const res = await axios.get(
        "/api/admin/items/"
      );
      setItems(res.data.items || []);
    } catch (err) {
      console.error("Items load error", err);
    }
  };

  /* ================= REMOVE ITEM ================= */
  const removeItem = async (id) => {
    if (!window.confirm("Remove this item?")) return;

    try {
      await axios.post(
        "/api/admin/remove-item/",
        { item_id: id }
      );
      alert("Item removed");
      loadItems();
    } catch (err) {
      console.error("Remove item error", err);
    }
  };

  const loadAdminChats = async () => {
    if (!adminChatToken) {
      setChatError("Please log in with the admin account to view all conversations.");
      return;
    }

    setLoadingChats(true);
    setChatError("");
    try {
      const res = await axios.get("/api/admin/chats/", {
        headers: { Authorization: `Bearer ${adminChatToken}` },
      });
      setChatConversations(res.data.conversations || []);
    } catch (err) {
      setChatError(err.response?.data?.error || "Could not load chats");
    } finally {
      setLoadingChats(false);
    }
  };

  const loadChatMessages = async (conversation) => {
    if (!adminChatToken) {
      setChatError("Please log in with the admin account to view all conversations.");
      return;
    }

    setSelectedChat(conversation);
    setChatMessages([]);
    setChatError("");
    try {
      const res = await axios.get("/api/chat/messages/", {
        params: { request_id: conversation.request_id },
        headers: { Authorization: `Bearer ${adminChatToken}` },
      });
      setChatMessages(res.data.messages || []);
    } catch (err) {
      setChatError(err.response?.data?.error || "Could not load chat messages");
    }
  };

  useEffect(() => {
    loadUsers();
    loadItems();
  }, []);

  const pendingApprovals = users.filter((u) => u.approved === 0).length;
  const activeItems = items.filter((item) => item.status === "active").length;

  return (
    <>
      <header>
        <div id="brand-name">
          <h1>Community Reuse & Exchange Hub</h1>
        </div>
        <div className="components">
          <NavLink to="/">Home</NavLink>
          <NavLink to="/login">Logout</NavLink>
        </div>
      </header>

      <main>
        <div className="adminPage-layout">
          <aside className="adminPage-sidebar">
            <div className="adminPage-sidebarHeader">
              <span className="adminPage-badge">Admin</span>
              <h3>Dashboard</h3>
            </div>

            <button
              className={activeSection === "dashboard" ? "active" : ""}
              onClick={() => setActiveSection("dashboard")}
            >
              Dashboard
            </button>

            <button
              className={activeSection === "users" ? "active" : ""}
              onClick={() => setActiveSection("users")}
            >
              Approve Users
            </button>

            <button
              className={activeSection === "items" ? "active" : ""}
              onClick={() => setActiveSection("items")}
            >
              Manage Items
            </button>

            <button
              className={activeSection === "chats" ? "active" : ""}
              onClick={() => {
                setActiveSection("chats");
                loadAdminChats();
              }}
            >
              Check Chats
            </button>
          </aside>

          <section className="adminPage-content">
            {activeSection === "dashboard" && (
              <>
                <div className="adminPage-hero">
                  <div>
                    <p className="adminPage-eyebrow">Operations overview</p>
                    <h2>Admin Dashboard</h2>
                  </div>
                </div>

                <div className="adminPage-cards">
                  <div className="adminPage-card">
                    <h3>Total Users</h3>
                    <p>{users.length}</p>
                  </div>

                  <div className="adminPage-card">
                    <h3>Pending Approvals</h3>
                    <p>{pendingApprovals}</p>
                  </div>

                  <div className="adminPage-card">
                    <h3>Total Items</h3>
                    <p>{items.length}</p>
                  </div>

                  <div className="adminPage-card">
                    <h3>Active Listings</h3>
                    <p>{activeItems}</p>
                  </div>
                </div>
              </>
            )}

            {activeSection === "users" && (
              <>
                <h2>User Approvals</h2>

                <div className="adminPage-tableWrap">
                  <table className="adminPage-table">
                    <thead>
                      <tr>
                        <th>Username</th>
                        <th>Email</th>
                        <th>Mobile</th>
                        <th>Status</th>
                        <th>Action</th>
                      </tr>
                    </thead>

                    <tbody>
                      {users.map((u, i) => (
                        <tr key={i}>
                          <td>{u.username}</td>
                          <td>{u.email}</td>
                          <td>{u.mobile}</td>
                          <td>
                            <span className={`adminPage-status ${u.approved === 1 ? "approved" : "pending"}`}>
                              {u.approved === 1 ? "Approved" : "Pending"}
                            </span>
                          </td>
                          <td>
                            {u.approved === 0 ? (
                              <button
                                className="adminPage-approveBtn"
                                onClick={() => approveUser(u.username)}
                              >
                                Approve
                              </button>
                            ) : (
                              "Approved"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {activeSection === "items" && (
              <>
                <h2>Manage Items</h2>

                <div className="adminPage-tableWrap">
                  <table className="adminPage-table">
                    <thead>
                      <tr>
                        <th>Image</th>
                        <th>Item Name</th>
                        <th>Description</th>
                        <th>Offer</th>
                        <th>Posted By</th>
                        <th>Status</th>
                        <th>Action</th>
                      </tr>
                    </thead>

                    <tbody>
                      {items.map((item, i) => (
                        <tr key={i}>
                          <td>
                            {item.image_url ? (
                              <img
                                src={imageSource(item.image_url)}
                                alt={item.item_name}
                                className="admin-item-thumb"
                              />
                            ) : (
                              <div className="admin-thumb-placeholder">No image</div>
                            )}
                          </td>
                          <td>{item.item_name}</td>
                          <td>{item.description}</td>
                          <td>{item.listing_type === "rent"
                            ? `Rent · ₹${Number(item.price || 0).toFixed(2)} / day · Late fee ₹${Number(item.late_fee_per_day || 0).toFixed(2)} per started overdue day`
                            : `Sale · ₹${Number(item.price || 0).toFixed(2)}`}</td>
                          <td>{item.username}</td>
                          <td>
                            <span className={`adminPage-status ${item.status === "active" ? "active" : "removed"}`}>
                              {item.status}
                            </span>
                          </td>
                          <td>
                            {item.status === "active" ? (
                              <button
                                className="adminPage-approveBtn danger"
                                onClick={() => removeItem(item.id)}
                              >
                                Remove
                              </button>
                            ) : (
                              "Removed"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {activeSection === "chats" && (
              <section className="admin-chats">
                <div className="admin-chats-heading">
                  <div>
                    <h2>Chats</h2>
                    <p>View conversations between members.</p>
                  </div>
                  <button
                    className="adminPage-approveBtn"
                    onClick={loadAdminChats}
                    disabled={loadingChats}
                  >
                    {loadingChats ? "Loading..." : "Refresh"}
                  </button>
                </div>

                {chatError && <p className="admin-chat-error" role="alert">{chatError}</p>}

                <div className="admin-chat-browser">
                  <div className="admin-chat-list" aria-label="Conversations">
                    {chatConversations.length ? chatConversations.map((conversation) => (
                      <button
                        key={conversation.request_id}
                        className={`admin-chat-conversation ${selectedChat?.request_id === conversation.request_id ? "selected" : ""}`}
                        onClick={() => loadChatMessages(conversation)}
                      >
                        <strong>{conversation.item_name}</strong>
                        <span>{conversation.requester} ↔ {conversation.owner}</span>
                        <small>{conversation.latest_message || "No messages yet"}</small>
                      </button>
                    )) : (
                      !loadingChats && !chatError && (
                        <p className="admin-chat-empty">No approved conversations found.</p>
                      )
                    )}
                  </div>

                  <div className="admin-chat-thread" aria-live="polite">
                    {selectedChat ? (
                      <>
                        <div className="admin-chat-thread-heading">
                          <h3>{selectedChat.item_name}</h3>
                          <span>{selectedChat.requester} ↔ {selectedChat.owner}</span>
                        </div>
                        {chatMessages.length ? chatMessages.map((message) => (
                          <article className="admin-chat-message" key={message.id}>
                            <strong>{message.sender}</strong>
                            <p>{message.message}</p>
                            <time>{new Date(`${message.created_at}Z`).toLocaleString()}</time>
                          </article>
                        )) : (
                          <p className="admin-chat-empty">No messages in this conversation.</p>
                        )}
                      </>
                    ) : (
                      <p className="admin-chat-empty">Select a conversation to view its messages.</p>
                    )}
                  </div>
                </div>
              </section>
            )}
          </section>
        </div>
      </main>

      <footer>
        <h4>© 2025 All Rights Reserved SAK Informatics</h4>
      </footer>
    </>
  );
};

export default Admin;
