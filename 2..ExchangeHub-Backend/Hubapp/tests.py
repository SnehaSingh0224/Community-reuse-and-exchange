from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import signing
from rest_framework.test import APIRequestFactory
from unittest.mock import patch, MagicMock
import json

from .views import (
    VisionConfigurationError,
    VisionServiceError,
    ADMIN_CHAT_TOKEN_SALT,
    add_item_api,
    admin_chat_conversations_api,
    chat_messages_api,
    detect_prohibited_items,
    item_name_matches_image,
)


class ProhibitedItemImageDetectionTests(TestCase):
    def setUp(self):
        self.image = SimpleUploadedFile(
            "item.jpg",
            b"test image bytes",
            content_type="image/jpeg",
        )

    @patch.dict("os.environ", {"GOOGLE_CLOUD_VISION_API_KEY": "test-key"})
    @patch("Hubapp.views.urlopen")
    def test_detects_prohibited_label(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "responses": [{
                "labelAnnotations": [
                    {"description": "Cigarette", "score": 0.91},
                    {"description": "Object", "score": 0.99},
                ],
            }],
        }).encode()
        mock_urlopen.return_value.__enter__.return_value = response

        result = detect_prohibited_items(self.image)

        self.assertEqual(result, {
            "labels": ["Cigarette", "Object"],
            "prohibited_items": [{
                "label": "Cigarette",
                "category": "tobacco and nicotine products",
            }],
        })

    @patch.dict("os.environ", {"GOOGLE_CLOUD_VISION_API_KEY": "test-key"})
    @patch("Hubapp.views.urlopen")
    def test_detects_weapon_label(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "responses": [{
                "labelAnnotations": [
                    {"description": "Handgun", "score": 0.9},
                ],
            }],
        }).encode()
        mock_urlopen.return_value.__enter__.return_value = response

        result = detect_prohibited_items(self.image)

        self.assertEqual(result["prohibited_items"], [{
            "label": "Handgun",
            "category": "weapons",
        }])

    @patch.dict("os.environ", {"GOOGLE_CLOUD_VISION_API_KEY": "test-key"})
    @patch("Hubapp.views.urlopen")
    def test_allows_unmatched_labels(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "responses": [{
                "labelAnnotations": [{"description": "Chair", "score": 0.99}],
            }],
        }).encode()
        mock_urlopen.return_value.__enter__.return_value = response

        self.assertEqual(detect_prohibited_items(self.image), {
            "labels": ["Chair"],
            "prohibited_items": [],
        })

    @patch.dict("os.environ", {}, clear=True)
    @patch("Hubapp.views.urlopen")
    def test_fails_closed_when_api_key_is_missing(self, mock_urlopen):
        with self.assertRaises(VisionConfigurationError):
            detect_prohibited_items(self.image)
        mock_urlopen.assert_not_called()

    @patch.dict("os.environ", {"GOOGLE_CLOUD_VISION_API_KEY": "test-key"})
    @patch("Hubapp.views.urlopen", side_effect=TimeoutError)
    def test_reports_vision_service_failure(self, mock_urlopen):
        with self.assertRaises(VisionServiceError):
            detect_prohibited_items(self.image)

    @patch("Hubapp.views.get_db_connection")
    @patch("Hubapp.views.detect_prohibited_items", return_value={
        "labels": ["Cigarette"],
        "prohibited_items": [{
            "label": "Cigarette",
            "category": "tobacco and nicotine products",
        }],
    })
    def test_listing_is_rejected_before_it_is_saved(self, mock_detect, mock_db):
        image = SimpleUploadedFile(
            "cigarette.jpg",
            b"test image bytes",
            content_type="image/jpeg",
        )
        request = APIRequestFactory().post(
            "/api/add-item/",
            {
                "username": "member",
                "item_name": "Cigarette",
                "description": "Test description",
                "item_price": "1",
                "image": image,
            },
            format="multipart",
        )

        response = add_item_api(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("Cigarette", response.data["error"])
        mock_detect.assert_called_once()
        mock_db.assert_not_called()

    @patch("Hubapp.views.get_db_connection")
    @patch("Hubapp.views.detect_prohibited_items", return_value={
        "labels": ["Chair", "Furniture"],
        "prohibited_items": [],
    })
    def test_listing_is_rejected_when_photo_does_not_match_name(self, mock_detect, mock_db):
        image = SimpleUploadedFile(
            "chair.jpg",
            b"test image bytes",
            content_type="image/jpeg",
        )
        request = APIRequestFactory().post(
            "/api/add-item/",
            {
                "username": "member",
                "item_name": "Mobile Phone",
                "description": "Test description",
                "item_price": "1",
                "image": image,
            },
            format="multipart",
        )

        response = add_item_api(request)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "The item and it's image is not matched")
        self.assertEqual(response.data["image_check"], "name_mismatch")
        self.assertEqual(response.data["detected_labels"], ["Chair", "Furniture"])
        mock_detect.assert_called_once()
        mock_db.assert_not_called()

    @patch("Hubapp.views.get_db_connection")
    @patch("Hubapp.views.save_uploaded_image", return_value="/static/uploads/chair.jpg")
    @patch("Hubapp.views.detect_prohibited_items", return_value={
        "labels": ["Chair", "Furniture"],
        "prohibited_items": [],
    })
    def test_listing_is_saved_when_photo_is_allowed_and_matches_name(
        self, mock_detect, mock_save_image, mock_db
    ):
        mock_db.return_value.__enter__.return_value.cursor.return_value.fetchone.return_value = {
            "id": 1,
        }
        image = SimpleUploadedFile(
            "chair.jpg",
            b"test image bytes",
            content_type="image/jpeg",
        )
        request = APIRequestFactory().post(
            "/api/add-item/",
            {
                "username": "member",
                "item_name": "Used Chair",
                "description": "Test description",
                "item_price": "1",
                "image": image,
            },
            format="multipart",
        )

        response = add_item_api(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["image_check"], "passed")
        mock_detect.assert_called_once()
        mock_save_image.assert_called_once()
        self.assertIs(mock_detect.call_args.args[0], mock_save_image.call_args.args[0])
        mock_db.assert_called_once()

    @patch.dict("os.environ", {}, clear=True)
    @patch("Hubapp.views.get_db_connection")
    @patch("Hubapp.views.save_uploaded_image")
    def test_listing_is_rejected_when_screening_is_not_configured(
        self, mock_save_image, mock_db
    ):
        image = SimpleUploadedFile(
            "potatoes.jpg",
            b"test image bytes",
            content_type="image/jpeg",
        )
        request = APIRequestFactory().post(
            "/api/add-item/",
            {
                "username": "member",
                "item_name": "Potatoes",
                "description": "Test description",
                "item_price": "1",
                "image": image,
            },
            format="multipart",
        )
        response = add_item_api(request)
        response = add_item_api(request)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["image_check"], "screening_unavailable")
        mock_save_image.assert_not_called()
        mock_db.assert_not_called()

    @patch("Hubapp.views.get_db_connection")
    @patch("Hubapp.views.detect_prohibited_items")
    def test_listing_without_uploaded_photo_is_rejected_even_with_image_url(self, mock_detect, mock_db):
        request = APIRequestFactory().post(
            "/api/add-item/",
            {
                "username": "member",
                "item_name": "Chair",
                "description": "Test description",
                "item_price": "1",
                "image_url": "https://example.com/chair.jpg",
            },
            format="multipart",
        )

        response = add_item_api(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("photo", response.data["error"].lower())
        mock_detect.assert_not_called()
        mock_db.assert_not_called()

    def test_item_name_matches_related_vision_labels(self):
        self.assertTrue(item_name_matches_image("Used blue Sofa", ["Couch", "Furniture"]))
        self.assertTrue(item_name_matches_image("Smartphone 12", ["Mobile phone", "Electronics"]))
        self.assertFalse(item_name_matches_image("Item 12", ["Furniture", "Chair"]))
        self.assertFalse(item_name_matches_image("Mobile phone", ["Furniture", "Chair"]))


class AdminChatTests(TestCase):
    @patch("Hubapp.views.get_db_connection")
    def test_admin_can_list_all_approved_conversations(self, mock_db):
        cursor = MagicMock()
        cursor.fetchone.return_value = {"id": 1, "role": "admin"}
        cursor.fetchall.return_value = [{
            "request_id": 42,
            "item_name": "Used Chair",
            "requester": "member_a",
            "owner": "member_b",
            "latest_message": "Thanks",
            "last_message_at": "2026-11-15 10:00:00",
        }]
        mock_db.return_value.cursor.return_value = cursor
        token = signing.dumps(
            {"username": "admin", "role": "admin"},
            salt=ADMIN_CHAT_TOKEN_SALT,
        )
        request = APIRequestFactory().get(
            "/api/admin/chats/",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        response = admin_chat_conversations_api(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["conversations"][0]["request_id"], 42)
        self.assertIn("WHERE r.status='approved'", cursor.execute.call_args_list[-1].args[0])

    @patch("Hubapp.views.get_db_connection")
    def test_non_admin_cannot_list_chat_conversations(self, mock_db):
        cursor = MagicMock()
        cursor.fetchone.return_value = {"id": 5, "role": "user"}
        mock_db.return_value.cursor.return_value = cursor
        token = signing.dumps(
            {"username": "member", "role": "user"},
            salt=ADMIN_CHAT_TOKEN_SALT,
        )
        request = APIRequestFactory().get(
            "/api/admin/chats/?username=member",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        response = admin_chat_conversations_api(request)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"], "Admin access required")
        cursor.execute.assert_not_called()

    @patch("Hubapp.views.get_db_connection")
    def test_chat_list_requires_signed_admin_token(self, mock_db):
        response = admin_chat_conversations_api(
            APIRequestFactory().get("/api/admin/chats/?username=admin")
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"], "Admin login required")
        mock_db.assert_not_called()

    @patch("Hubapp.views.get_db_connection")
    def test_admin_can_read_but_not_send_chat_messages(self, mock_db):
        cursor = MagicMock()
        cursor.fetchone.side_effect = [
            {"id": 1, "role": "admin"},
            {"requester_id": 2, "owner_id": 3, "status": "approved"},
        ]
        cursor.fetchall.return_value = [{
            "id": 9,
            "message": "Hello",
            "created_at": "2026-11-15 10:00:00",
            "sender": "member_a",
        }]
        mock_db.return_value.cursor.return_value = cursor
        factory = APIRequestFactory()
        token = signing.dumps(
            {"username": "admin", "role": "admin"},
            salt=ADMIN_CHAT_TOKEN_SALT,
        )

        get_response = chat_messages_api(factory.get(
            "/api/chat/messages/?request_id=42",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        ))

        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.data["messages"][0]["message"], "Hello")

        cursor.reset_mock()
        cursor.fetchone.side_effect = [
            {"id": 1, "role": "admin"},
            {"requester_id": 2, "owner_id": 3, "status": "approved"},
        ]
        post_response = chat_messages_api(factory.post(
            "/api/chat/messages/",
            {"username": "admin", "request_id": 42, "message": "Admin reply"},
            format="json",
        ))

        self.assertEqual(post_response.status_code, 403)
        self.assertEqual(cursor.execute.call_count, 2)
