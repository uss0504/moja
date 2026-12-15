import asyncio
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import discord_bot


class SpeedrunTimerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.timer_path = Path(self.temp_directory.name) / "speedrun_timers.json"
        self.timer_path_patch = patch.object(
            discord_bot,
            "SPEEDRUN_TIMER_PATH",
            self.timer_path,
        )
        self.timers_patch = patch.object(discord_bot, "SPEEDRUN_TIMERS", {})
        self.lock_patch = patch.object(
            discord_bot,
            "SPEEDRUN_TIMER_LOCK",
            asyncio.Lock(),
        )
        self.timer_path_patch.start()
        self.timers_patch.start()
        self.lock_patch.start()

    def tearDown(self):
        self.lock_patch.stop()
        self.timers_patch.stop()
        self.timer_path_patch.stop()
        self.temp_directory.cleanup()

    async def test_timer_state_is_saved_and_finished(self):
        started_at = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        ended_at = datetime(2026, 1, 1, 12, 1, 30, tzinfo=timezone.utc)

        with patch.object(
            discord_bot,
            "utc_now",
            side_effect=[started_at, ended_at],
        ):
            await discord_bot.register_speedrun_result(
                123,
                456,
                ["랜덤 보스: 보스 A", "랜덤 보스: 보스 B"],
            )
            await discord_bot.start_speedrun_timer(123, 456)
            _, elapsed_seconds = await discord_bot.finish_speedrun_timer(123)

        timer = discord_bot.SPEEDRUN_TIMERS["123"]
        self.assertEqual(timer["status"], "completed")
        self.assertEqual(
            timer["boss_list"],
            ["랜덤 보스: 보스 A", "랜덤 보스: 보스 B"],
        )
        self.assertEqual(timer["started_at"], int(started_at.timestamp() * 1000))
        self.assertEqual(timer["ended_at"], int(ended_at.timestamp() * 1000))
        self.assertIsInstance(timer["started_at"], int)
        self.assertIsInstance(timer["ended_at"], int)
        self.assertEqual(timer["elapsed_seconds"], 90)
        self.assertEqual(
            discord_bot.load_speedrun_timers()["123"],
            timer,
        )

    async def test_start_and_end_buttons_record_and_delete_after_delay(self):
        started_at = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        ended_at = datetime(2026, 1, 1, 12, 2, tzinfo=timezone.utc)
        message = Mock(id=123, content="스피드런 보스")
        message.channel.id = 456
        message.edit = AsyncMock()
        message.delete = AsyncMock()
        interaction = Mock()
        interaction.response.defer = AsyncMock()
        interaction.followup.send = AsyncMock()
        interaction.message = message
        interaction.user.mention = "<@123>"
        view = discord_bot.SpeedrunTimerView()
        start_button = view.children[0]
        abandon_button = view.children[1]
        complete_button = view.children[2]

        with patch.object(discord_bot, "utc_now", return_value=started_at):
            await discord_bot.register_speedrun_result(
                123,
                456,
                ["랜덤 보스: 보스 A"],
            )
            with patch.object(
                discord_bot,
                "send_countdown",
                new=AsyncMock(),
            ) as countdown:
                await start_button.callback(interaction)

        running_view = next(
            call.kwargs["view"]
            for call in message.edit.await_args_list
            if "view" in call.kwargs
            and call.kwargs["view"].children[1].disabled is False
            and call.kwargs["view"].children[2].disabled is False
        )
        start_timestamp_call = next(
            call
            for call in message.edit.await_args_list
            if call.kwargs.get("content", "").startswith("스피드런 보스")
        )
        self.assertIn(
            f"<t:{int(started_at.timestamp())}:T>",
            start_timestamp_call.kwargs["content"],
        )
        self.assertTrue(running_view.children[0].disabled)
        self.assertFalse(running_view.children[1].disabled)
        self.assertFalse(running_view.children[2].disabled)
        self.assertEqual(
            discord_bot.SPEEDRUN_TIMERS["123"]["status"],
            "running",
        )
        countdown.assert_awaited_once_with(interaction, "<@123>")

        elapsed_message = Mock()
        elapsed_message.delete = AsyncMock()
        interaction.followup.send.return_value = elapsed_message
        scheduled_tasks = []

        with patch.object(discord_bot, "utc_now", return_value=ended_at):
            with patch.object(
                discord_bot.asyncio,
                "create_task",
                side_effect=scheduled_tasks.append,
            ):
                await complete_button.callback(interaction)

        self.assertEqual(len(scheduled_tasks), 2)
        for task in scheduled_tasks:
            self.assertEqual(task.cr_frame.f_locals["delay"], discord_bot.DELETE_AFTER)
            task.close()
        interaction.followup.send.assert_awaited_with(
            "🏁 스피드런 완료 시간: **00:02:00**",
            ephemeral=False,
            wait=True,
        )
        completed_view = message.edit.await_args.kwargs["view"]
        self.assertTrue(completed_view.children[0].disabled)
        self.assertTrue(completed_view.children[1].disabled)
        self.assertTrue(completed_view.children[2].disabled)
        self.assertEqual(
            discord_bot.SPEEDRUN_TIMERS["123"]["elapsed_seconds"],
            120,
        )

    async def test_abandon_before_start_keeps_no_timer_record(self):
        message = Mock(id=123, content="스피드런 보스")
        message.channel.id = 456
        message.edit = AsyncMock()
        message.delete = AsyncMock()
        interaction = Mock()
        interaction.response.defer = AsyncMock()
        interaction.followup.send = AsyncMock()
        interaction.message = message
        interaction.user.mention = "<@123>"
        view = discord_bot.SpeedrunTimerView()

        await discord_bot.register_speedrun_result(
            123,
            456,
            ["보스 A"],
        )
        self.assertFalse(view.children[1].disabled)
        await view.children[1].callback(interaction)

        timer = discord_bot.SPEEDRUN_TIMERS["123"]
        self.assertEqual(timer["status"], "fail")
        self.assertIsNone(timer["started_at"])
        self.assertIsNone(timer["ended_at"])
        self.assertIsNone(timer["elapsed_seconds"])
        self.assertEqual(timer["boss_list"], ["보스 A"])

    async def test_abandon_records_fail_without_end_time(self):
        started_at = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        message = Mock(id=123, content="스피드런 보스")
        message.channel.id = 456
        message.edit = AsyncMock()
        message.delete = AsyncMock()
        interaction = Mock()
        interaction.response.defer = AsyncMock()
        interaction.followup.send = AsyncMock()
        interaction.message = message
        interaction.user.mention = "<@123>"
        view = discord_bot.SpeedrunTimerView()

        await discord_bot.register_speedrun_result(
            123,
            456,
            ["보스 A"],
        )
        with patch.object(discord_bot, "utc_now", return_value=started_at):
            with patch.object(
                discord_bot,
                "send_countdown",
                new=AsyncMock(),
            ):
                await view.children[0].callback(interaction)

        fail_message = Mock()
        fail_message.delete = AsyncMock()
        interaction.followup.send.return_value = fail_message
        scheduled_tasks = []
        with patch.object(
            discord_bot.asyncio,
            "create_task",
            side_effect=scheduled_tasks.append,
        ):
            await view.children[1].callback(interaction)

        timer = discord_bot.SPEEDRUN_TIMERS["123"]
        self.assertEqual(timer["status"], "fail")
        self.assertIsNone(timer["ended_at"])
        self.assertIsNone(timer["elapsed_seconds"])
        self.assertEqual(len(scheduled_tasks), 2)
        for task in scheduled_tasks:
            task.close()
        interaction.followup.send.assert_awaited_with(
            "🏳️ 스피드런을 포기했습니다.",
            ephemeral=False,
            wait=True,
        )

    async def test_countdown_updates_one_message_for_the_user(self):
        interaction = Mock()
        countdown_message = Mock()
        countdown_message.edit = AsyncMock()
        start_message = Mock()
        start_message.delete = AsyncMock()
        interaction.followup.send = AsyncMock(
            side_effect=[
                countdown_message,
                start_message,
            ]
        )
        scheduled_tasks = []

        with patch.object(discord_bot.asyncio, "sleep", new=AsyncMock()):
            with patch.object(
                discord_bot.asyncio,
                "create_task",
                side_effect=scheduled_tasks.append,
            ):
                await discord_bot.send_countdown(interaction, "<@123>")

        interaction.followup.send.assert_any_await(
            "<@123> 스피드런 시작까지 **5초**",
            ephemeral=False,
            wait=True,
        )
        interaction.followup.send.assert_any_await(
            "<@123> 스피드런 **시작!**",
            ephemeral=False,
            wait=True,
        )
        self.assertEqual(
            [
                call.kwargs["content"]
                for call in countdown_message.edit.await_args_list
            ],
            [
                "<@123> 스피드런 시작까지 **4초**",
                "<@123> 스피드런 시작까지 **3초**",
                "<@123> 스피드런 시작까지 **2초**",
                "<@123> 스피드런 시작까지 **1초**",
            ],
        )
        self.assertEqual(len(scheduled_tasks), 2)
        for task in scheduled_tasks:
            task.close()

    async def test_slash_command_registers_boss_list(self):
        process = Mock()
        process.returncode = 0
        process.communicate = AsyncMock(
            return_value=("랜덤 보스: 보스 A".encode(), b"")
        )
        response = Mock(id=123)
        response.channel.id = 456
        interaction = Mock()
        interaction.response.defer = AsyncMock()
        interaction.followup.send = AsyncMock(return_value=response)

        with patch.object(
            discord_bot.asyncio,
            "create_subprocess_exec",
            new=AsyncMock(return_value=process),
        ):
            await discord_bot.speedrun.callback(interaction, 1)

        self.assertEqual(
            discord_bot.SPEEDRUN_TIMERS["123"]["boss_list"],
            ["보스 A"],
        )

    async def test_legacy_iso_timestamp_is_supported(self):
        discord_bot.SPEEDRUN_TIMERS["123"] = {
            "channel_id": 456,
            "started_at": "2026-01-01T12:00:00+00:00",
            "ended_at": None,
            "elapsed_seconds": None,
            "status": "running",
        }
        ended_at = datetime(2026, 1, 1, 12, 0, 30, tzinfo=timezone.utc)

        with patch.object(discord_bot, "utc_now", return_value=ended_at):
            _, elapsed_seconds = await discord_bot.finish_speedrun_timer(123)

        self.assertEqual(elapsed_seconds, 30)
        self.assertEqual(
            discord_bot.SPEEDRUN_TIMERS["123"]["ended_at"],
            int(ended_at.timestamp() * 1000),
        )

    async def test_legacy_second_timestamp_is_converted_to_milliseconds(self):
        discord_bot.SPEEDRUN_TIMERS["123"] = {
            "channel_id": 456,
            "started_at": int(
                datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc).timestamp()
            ),
            "ended_at": None,
            "elapsed_seconds": None,
            "status": "running",
        }
        ended_at = datetime(2026, 1, 1, 12, 0, 1, 500000, tzinfo=timezone.utc)

        with patch.object(discord_bot, "utc_now", return_value=ended_at):
            _, elapsed_seconds = await discord_bot.finish_speedrun_timer(123)

        self.assertEqual(elapsed_seconds, 1)
        self.assertEqual(
            discord_bot.SPEEDRUN_TIMERS["123"]["ended_at"],
            int(ended_at.timestamp() * 1000),
        )


if __name__ == "__main__":
    unittest.main()
