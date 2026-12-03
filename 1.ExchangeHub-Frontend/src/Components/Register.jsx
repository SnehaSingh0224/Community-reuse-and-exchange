import "./Register.css";
import axios from "axios";
import { useState } from "react";

const Register = () => {
  const [message, setMessage] = useState("");
  const [msgType, setMsgType] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [form, setForm] = useState({
    username: "",
    email: "",
    password: "",
    confirm_password: "",
    mobile: "",
    address: "",
  });

  const handleChange = (e) => {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");

    if (form.password !== form.confirm_password) {
      setMsgType("error");
      setMessage("Passwords do not match.");
      return;
    }

    if (!form.username || !form.email || !form.password || !form.mobile || !form.address) {
      setMsgType("error");
      setMessage("Please fill in all required fields.");
      return;
    }

    setIsSubmitting(true);

    try {
      const res = await axios.post("/api/register/", form);

      if (res.data.error) {
        setMsgType("error");
        setMessage(res.data.error);
      } else {
        setMsgType("success");
        setMessage(res.data.success || "Registration successful.");
        setForm({
          username: "",
          email: "",
          password: "",
          confirm_password: "",
          mobile: "",
          address: "",
        });
      }
    } catch (error) {
      setMsgType("error");
      setMessage(
        error.response?.data?.error ||
          "Could not connect to the server. Please make sure the backend is running."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <main className="register-page">
        <div className="register-container">
          <div className="register-header">
            <span className="register-badge">Create account</span>
            <h1>Join ExchangeHub</h1>
            <p>Start sharing and exchanging items with your community.</p>
          </div>

          {message && <p className={`msg ${msgType}`}>{message}</p>}

          <form onSubmit={handleSubmit} className="register-form">
            <div className="row">
              <label htmlFor="username">Full Name</label>
              <input
                id="username"
                type="text"
                name="username"
                value={form.username}
                placeholder="Enter full name"
                autoFocus
                onChange={handleChange}
                required
              />
            </div>

            <div className="row">
              <label htmlFor="email">Email Address</label>
              <input
                id="email"
                type="email"
                name="email"
                value={form.email}
                placeholder="you@example.com"
                onChange={handleChange}
                required
              />
            </div>

            <div className="row two-col">
              <div>
                <label htmlFor="password">Password</label>
                <input
                  id="password"
                  type="password"
                  name="password"
                  value={form.password}
                  placeholder="Enter password"
                  onChange={handleChange}
                  required
                />
              </div>

              <div>
                <label htmlFor="confirm_password">Confirm Password</label>
                <input
                  id="confirm_password"
                  type="password"
                  name="confirm_password"
                  value={form.confirm_password}
                  placeholder="Re-enter password"
                  onChange={handleChange}
                  required
                />
              </div>
            </div>

            <div className="row">
              <label htmlFor="mobile">Mobile Number</label>
              <input
                id="mobile"
                type="text"
                name="mobile"
                value={form.mobile}
                placeholder="Enter mobile number"
                onChange={handleChange}
                required
              />
            </div>

            <div className="row">
              <label htmlFor="address">Address</label>
              <input
                id="address"
                type="text"
                name="address"
                value={form.address}
                placeholder="Enter full address"
                onChange={handleChange}
                required
              />
            </div>

            <button type="submit" className="register-btn" disabled={isSubmitting}>
              {isSubmitting ? "Registering..." : "Register"}
            </button>
          </form>
        </div>
      </main>

      <footer className="site-footer register-footer">
        <h4>&copy; 2025 All Rights Reserved SAK Informatics</h4>
      </footer>
    </>
  );
};

export default Register;
