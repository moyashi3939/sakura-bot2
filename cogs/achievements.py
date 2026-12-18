"""Server achievements tracked in the shared PostgreSQL database."""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from utils.db import get_pool
from utils.perms import admin_or_owner
from utils.ranking_view import ShowLowerRanking
from cogs.music_tags import MUSIC_TAGS

logger = logging.getLogger(__name__)

ACHIEVEMENTS = {
    "first_message": ("はじめの一歩", "実績機能を有効にした後、初めてメッセージを送る", "💬"),
    "messages_100": ("おしゃべり好き", "メッセージを100件送る", "🗨️"),
    "messages_500": ("常連さん", "メッセージを500件送る", "🧑‍🤝‍🧑"),
    "messages_1000": ("おしゃべりマスター", "メッセージを1,000件送る", "📣"),
    "messages_5000": ("サーバーの語り部", "メッセージを5,000件送る", "📚"),
    "first_reaction": ("気持ちを伝えよう", "初めてリアクションを付ける", "✨"),
    "reactions_10": ("反応上手", "リアクションを10回付ける", "👏"),
    "reactions_100": ("リアクション名人", "リアクションを100回付ける", "🌟"),
    "reactions_500": ("リアクションコレクター", "リアクションを500回付ける", "🎉"),
    "night_owl": ("丑三つ時の住人", "午前2時から4時の間に投稿する", "🌙"),
    "morning_greeting": ("朝一番の挨拶", "午前5時から7時に「おはよう」と投稿する", "🌅"),
    "new_year": ("年越しの瞬間", "1月1日の0時台に投稿する", "🎍"),
    "perfect_time": ("ジャストタイム", "00分00秒またはゾロ目の時刻に投稿する", "⏰"),
    "time_traveler": ("浦島太郎", "30日以上ぶりに投稿する", "🐢"),
    "quick_reply": ("早打ち", "誰かの投稿に1秒以内に返信する", "⚡"),
    "grass_100": ("草原の主", "「w」または「草」を累計100回使う", "🌱"),
    "long_message": ("長文おつかれ", "120文字以上の投稿をする", "📝"),
    "textless_10_days": ("言葉はいらない", "画像やスタンプだけの投稿を10日連続でする", "🖼️"),
    "daily_reactions_20": ("リアクション職人", "1日に別々の投稿へ20回リアクションする", "🎨"),
    "quick_changes_10": ("優柔不断", "投稿から5秒以内の編集または削除を10回行う", "🌀"),
    "unknown_command": ("存在しない記憶", "存在しないプレフィックスコマンドを実行しようとする", "🫥"),
    "unlucky_streak": ("ガチャ爆死", "おみくじで2回連続「大凶」を引く", "💀"),
    "lucky_streak": ("豪運", "ダイスで2回連続クリティカルを出す", "🍀"),
    "quick_exit": ("一瞬の顔出し", "VC入室から5秒以内に退出する", "👋"),
    "solo_voice_10m": ("ぼっち通話", "1人きりのVCに10分滞在する", "🎧"),
    "secret_midnight": ("深夜の秘密", "午前3時33分に投稿する", "🕵️"),
    "flag_recovery": ("見事なフラグ回収", "「寝る」「落ちる」と言ってから30分後も投稿またはVC参加を続ける", "🚩"),
    "number_magic": ("数字の魔術師", "直前に投稿されたダイス結果と同じ数字を投稿する", "🔢"),
    "link_delivery": ("リンクの配達員", "URL・画像・動画を累計100回共有する", "📦"),
    "rainbow_reactions": ("七色のリアクション", "自分の投稿に異なるリアクションが7種類付く", "🌈"),
    "emoji_complete": ("コンプリートへの道", "サーバーのカスタム絵文字を全種類使う", "🧩"),
    "streak_7": ("連続ログイン 7日", "7日連続で1日1回以上投稿する", "🔥"),
    "streak_30": ("連続ログイン 30日", "30日連続で1日1回以上投稿する", "📅"),
    "streak_100": ("連続ログイン 100日", "100日連続で1日1回以上投稿する", "🏆"),
    "april_fools": ("嘘つきの祭典", "4月1日に「嘘」または「エイプリルフール」と投稿する", "🤥"),
    "christmas_voice": ("聖夜の通話", "12月25日にVCへ参加する", "🎄"),
    "text_rank_bronze": ("青銅級への昇格", "発言ランクをBronze（青銅級）にする", "🗡️"),
    "text_rank_silver": ("白銀級への昇格", "発言ランクをSilver（白銀級）にする", "⚔️"),
    "text_rank_gold": ("黄金級への昇格", "発言ランクをGold（黄金級）にする", "🥇"),
    "text_rank_platinum": ("白金級への昇格", "発言ランクをPlatinum（白金級）にする", "⚜️"),
    "text_rank_mythril": ("神銀級への昇格", "発言ランクをMythril（神銀級）にする", "🔮"),
    "text_rank_adamantite": ("金剛級への昇格", "発言ランクをAdamantite（金剛級）にする", "🛡️"),
    "text_rank_legend": ("伝説の勇者", "発言ランクをLegend（伝説の勇者）にする", "👑"),
    "text_rank_god": ("神への到達", "発言ランクをGod（神）にする", "🪽"),
    "vc_rank_active": ("アクティブスピーカー", "VCランクをActive Speaker（アクティブ）にする", "🎧"),
    "vc_rank_elite": ("エリート通話者", "VCランクをTalker Elite（エリート通話者）にする", "⭐"),
    "vc_rank_legend": ("音の伝説", "VCランクをSound Legend（音の伝説）にする", "💎"),
    "vc_rank_master": ("声の神", "VCランクをVoice Master（声の神）にする", "🎙️"),
    "dice_hater": ("僕らはダイスに嫌われている", "1d100でファンブル（96〜100）を2回連続で出す", "🎲"),
    "photographer": ("写真家", "1回のメッセージで写真を10枚以上送信する", "📸"),
    "minimalist": ("ミニマリスト", "2文字以内のメッセージを送信する", "✂️"),
    "ah": ("あ！", "「あ」と送信する", "❗"),
    "study_omikuji": ("何やってるんですか", "おみくじで5回「勉強」を引く", "📚"),
    "pro_tweeter": ("プロツイッタラー", "140文字ちょうどのメッセージを送信する", "📝"),
    "simultaneous_chat": ("ぽまいらｹｺｰﾝ汁w", "別のメンバーと1秒以内にメッセージを送信する", "💞"),
    "same_text_10": ("ガッツファイヤ", "別のメンバーと10文字以上の同じ文章を送信する", "🔥"),
    "yatta": ("ガチでおめでとう", "「やったー」を含むメッセージを送信する", "🎊"),
    "new_year_rta": ("あけおめRTA", "1月1日0:00〜0:00:59に「あけおめ」または「あけましておめでとうございます」と送信する", "🎍"),
    "hanshin_334": ("なんでや！阪神関係ないやろ！", "03:34・13:34・23:34に投稿する、または「334」を含める", "🐯"),
}
TEXT_RANK_MILESTONES = {
    5: "text_rank_bronze", 25: "text_rank_silver", 50: "text_rank_gold",
    100: "text_rank_platinum", 200: "text_rank_mythril", 400: "text_rank_adamantite",
    600: "text_rank_legend", 777: "text_rank_god",
}
VC_RANK_MILESTONES = {
    50: "vc_rank_active", 150: "vc_rank_elite", 300: "vc_rank_legend", 500: "vc_rank_master",
}
MESSAGE_MILESTONES = {
    1: "first_message", 100: "messages_100", 500: "messages_500",
    1000: "messages_1000", 5000: "messages_5000",
}
REACTION_MILESTONES = {
    1: "first_reaction", 10: "reactions_10", 100: "reactions_100",
    500: "reactions_500",
}
CUSTOM_EMOJI_RE = re.compile(r"<a?:[A-Za-z0-9_]{2,32}:\d{15,22}>")


def is_emoji_only(text: str) -> bool:
    """Return true for emoji-only text, including custom Discord emoji tokens."""
    text = text.strip()
    if not text:
        return False
    custom_only = CUSTOM_EMOJI_RE.sub("", text).strip() == "" and bool(CUSTOM_EMOJI_RE.search(text))
    has_emoji = custom_only or any(
        0x1F000 <= ord(char) <= 0x1FAFF or 0x2600 <= ord(char) <= 0x27BF
        for char in text
    )
    allowed = all(
        char.isspace() or char in "\u200d\ufe0e\ufe0f\u20e3#*0123456789"
        or 0x1F000 <= ord(char) <= 0x1FAFF
        or 0x2600 <= ord(char) <= 0x27BF
        for char in CUSTOM_EMOJI_RE.sub("", text)
    )
    return has_emoji and allowed


class AchievementPaginator(discord.ui.View):
    FILTERS = (
        ("all", "ぜんぶ", "このカテゴリの項目をすべて表示"),
        ("achieved", "達成済", "すでに獲得したものだけ"),
        ("unachieved", "未達成（ぜんぶ）", "未獲得のもの。条件が伏せられたものも含む"),
        ("unachieved_known", "未達成（条件判明済み）", "未獲得で、条件が判明しているものだけ"),
    )

    def __init__(
        self,
        datasets: dict[str, dict],
        owner_id: int,
        category: str = "achievements",
    ):
        super().__init__(timeout=180)
        self.datasets = datasets
        self.owner_id = owner_id
        self.current_page = 0
        self.message = None
        self.category = category
        self.filter_key = "all"
        self.category_select = discord.ui.Select(
            placeholder="カテゴリを選ぶ",
            options=[
                discord.SelectOption(label="通常", value="achievements", emoji="🏅"),
                discord.SelectOption(label="音ゲー関連実績", value="music_tags", emoji="🎵"),
            ],
            row=1,
        )
        self.category_select.callback = self._select_category
        self.filter_select = discord.ui.Select(
            placeholder="ぜんぶ",
            options=[
                discord.SelectOption(label=label, value=value, description=description)
                for value, label, description in self.FILTERS
            ],
            row=2,
        )
        self.filter_select.callback = self._select_filter
        self.previous_button = discord.ui.Button(
            label="◀ 前", style=discord.ButtonStyle.secondary, row=0
        )
        self.previous_button.callback = self._previous
        self.page_counter = discord.ui.Button(
            label="1/1", style=discord.ButtonStyle.secondary, disabled=True, row=0
        )
        self.next_button = discord.ui.Button(
            label="次 ▶", style=discord.ButtonStyle.secondary, row=0
        )
        self.next_button.callback = self._next
        self.add_item(self.category_select)
        self.add_item(self.filter_select)
        self.add_item(self.previous_button)
        self.add_item(self.page_counter)
        self.add_item(self.next_button)
        self._update_components()

    def _filtered_entries(self) -> list[dict]:
        entries = self.datasets[self.category]["entries"]
        if self.filter_key == "achieved":
            return [entry for entry in entries if entry["achieved"]]
        if self.filter_key == "unachieved":
            return [entry for entry in entries if not entry["achieved"]]
        if self.filter_key == "unachieved_known":
            return [
                entry for entry in entries
                if not entry["achieved"] and entry["known"]
            ]
        return entries

    def _update_components(self):
        for option in self.category_select.options:
            option.default = option.value == self.category
        for option in self.filter_select.options:
            option.default = option.value == self.filter_key
        selected_filter = next(
            label for value, label, _description in self.FILTERS
            if value == self.filter_key
        )
        self.filter_select.placeholder = selected_filter
        entries = self._filtered_entries()
        last_page = max(0, (len(entries) - 1) // 10)
        self.previous_button.disabled = self.current_page == 0
        self.next_button.disabled = self.current_page >= last_page
        self.page_counter.label = f"{self.current_page + 1}/{last_page + 1}"

    def make_embed(self) -> discord.Embed:
        dataset = self.datasets[self.category]
        entries = self._filtered_entries()
        start = self.current_page * 10
        page_entries = entries[start : start + 10]
        lines = [entry["line"] for entry in page_entries]
        if not lines:
            lines = ["条件に合う項目はありません。"]
        embed = discord.Embed(
            title=dataset["title"],
            description="\n".join(lines),
            color=dataset["color"],
        )
        for field_name, field_value in dataset.get("fields", []):
            embed.add_field(name=field_name, value=field_value, inline=True)
        if dataset.get("thumbnail"):
            embed.set_thumbnail(url=dataset["thumbnail"])
        page_count = max(1, (len(entries) + 9) // 10)
        embed.set_footer(
            text=f"{self.current_page + 1}/{page_count}ページ • 1ページ10件"
        )
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "この表示はコマンドを実行した人だけ操作できます。", ephemeral=True
            )
            return False
        return True

    async def _select_category(self, interaction: discord.Interaction):
        self.category = self.category_select.values[0]
        self.current_page = 0
        self._update_components()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    async def _select_filter(self, interaction: discord.Interaction):
        self.filter_key = self.filter_select.values[0]
        self.current_page = 0
        self._update_components()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    async def _previous(self, interaction: discord.Interaction):
        self.current_page -= 1
        self._update_components()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    async def _next(self, interaction: discord.Interaction):
        self.current_page += 1
        self._update_components()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    async def on_timeout(self):
        if self.message:
            for item in self.children:
                item.disabled = True
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class AchievementsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db_pool = None
        self.voice_sessions: dict[tuple[int, int], tuple[datetime, int, asyncio.Task]] = {}
        self.flag_tasks: dict[tuple[int, int], asyncio.Task] = {}
        self.last_chat_activity: dict[tuple[int, int], datetime] = {}
        self.last_dice_result: dict[int, tuple[int, int]] = {}
        self.message_owners: dict[int, int] = {}
        self.recent_guild_messages: dict[int, tuple[int, datetime]] = {}
        self.recent_exact_texts: dict[tuple[int, str], tuple[int, datetime]] = {}

    async def cog_load(self):
        self.db_pool = await get_pool(self.bot)
        async with self.db_pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_stats (
                    guild_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    messages BIGINT NOT NULL DEFAULT 0,
                    reactions BIGINT NOT NULL DEFAULT 0,
                    grass_count BIGINT NOT NULL DEFAULT 0,
                    quick_changes BIGINT NOT NULL DEFAULT 0,
                    shared_count BIGINT NOT NULL DEFAULT 0,
                    study_omikuji_count BIGINT NOT NULL DEFAULT 0,
                    last_message_at TIMESTAMPTZ,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await conn.execute("ALTER TABLE achievement_stats ADD COLUMN IF NOT EXISTS grass_count BIGINT NOT NULL DEFAULT 0")
            await conn.execute("ALTER TABLE achievement_stats ADD COLUMN IF NOT EXISTS quick_changes BIGINT NOT NULL DEFAULT 0")
            await conn.execute("ALTER TABLE achievement_stats ADD COLUMN IF NOT EXISTS last_message_at TIMESTAMPTZ")
            await conn.execute("ALTER TABLE achievement_stats ADD COLUMN IF NOT EXISTS shared_count BIGINT NOT NULL DEFAULT 0")
            await conn.execute("ALTER TABLE achievement_stats ADD COLUMN IF NOT EXISTS study_omikuji_count BIGINT NOT NULL DEFAULT 0")
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS sakura_achievement_unlocks (
                    guild_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    achievement_id TEXT NOT NULL,
                    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (guild_id, user_id, achievement_id)
                )
            """)
            # Keep the achievement store isolated from unrelated tables that may share
            # the generic name `user_achievements` in an existing database.
            legacy_columns = await conn.fetch("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'user_achievements'
            """)
            legacy_column_names = {row["column_name"] for row in legacy_columns}
            if {"guild_id", "user_id", "achievement_id"} <= legacy_column_names:
                unlocked_at = "unlocked_at" if "unlocked_at" in legacy_column_names else "NOW()"
                await conn.execute(f"""
                    INSERT INTO sakura_achievement_unlocks (guild_id, user_id, achievement_id, unlocked_at)
                    SELECT guild_id, user_id, achievement_id, {unlocked_at}
                    FROM user_achievements
                    WHERE guild_id IS NOT NULL AND user_id IS NOT NULL AND achievement_id IS NOT NULL
                    ON CONFLICT DO NOTHING
                """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_daily_reactions (
                    guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
                    day DATE NOT NULL, message_id BIGINT NOT NULL,
                    PRIMARY KEY (guild_id, user_id, day, message_id)
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_daily_posts (
                    guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
                    day DATE NOT NULL, textless BOOLEAN NOT NULL DEFAULT FALSE,
                    PRIMARY KEY (guild_id, user_id, day)
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_random_streaks (
                    guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
                    kind TEXT NOT NULL, streak INT NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id, kind)
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_user_days (
                    guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, day DATE NOT NULL,
                    PRIMARY KEY (guild_id, user_id, day)
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_custom_emoji_use (
                    guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, emoji_id BIGINT NOT NULL,
                    PRIMARY KEY (guild_id, user_id, emoji_id)
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS achievement_message_reactions (
                    guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, message_id BIGINT NOT NULL,
                    emoji_key TEXT NOT NULL,
                    PRIMARY KEY (guild_id, user_id, message_id, emoji_key)
                )
            """)

    async def _record(self, guild_id: int, user_id: int, kind: str):
        column = "messages" if kind == "message" else "reactions"
        milestones = MESSAGE_MILESTONES if kind == "message" else REACTION_MILESTONES
        newly_unlocked = []
        async with self.db_pool.acquire() as conn:
            count = await conn.fetchval(f"""
                INSERT INTO achievement_stats (guild_id, user_id, {column})
                VALUES ($1, $2, 1)
                ON CONFLICT (guild_id, user_id) DO UPDATE
                SET {column} = achievement_stats.{column} + 1
                RETURNING {column}
            """, guild_id, user_id)
            candidates = []
            if kind == "message":
                first_message_unlocked = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM sakura_achievement_unlocks
                        WHERE guild_id=$1 AND user_id=$2 AND achievement_id='first_message'
                    )
                """, guild_id, user_id)
                if not first_message_unlocked:
                    candidates.append("first_message")
            milestone = milestones.get(count)
            if milestone and milestone not in candidates:
                candidates.append(milestone)

            for achievement_id in candidates:
                ordinal = None
                async with conn.transaction():
                    # Serialize the same achievement within a server so its ordinal is accurate.
                    await conn.fetchval(
                        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                        f"{guild_id}:{achievement_id}",
                    )
                    inserted = await conn.fetchval("""
                        INSERT INTO sakura_achievement_unlocks (guild_id, user_id, achievement_id)
                        VALUES ($1, $2, $3) ON CONFLICT DO NOTHING
                        RETURNING achievement_id
                    """, guild_id, user_id, achievement_id)
                    if inserted:
                        ordinal = await conn.fetchval("""
                            SELECT COUNT(*) FROM sakura_achievement_unlocks
                            WHERE guild_id = $1 AND achievement_id = $2
                        """, guild_id, achievement_id)
                if ordinal is not None:
                    newly_unlocked.append((achievement_id, ordinal))

        for achievement_id, ordinal in newly_unlocked:
            await self._send_unlock_notice(guild_id, user_id, achievement_id, ordinal)
        if newly_unlocked:
            await self._sync_winner_role(guild_id)

    async def _unlock(self, guild_id: int, user_id: int, achievement_id: str):
        ordinal = None
        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                await conn.fetchval(
                    "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                    f"{guild_id}:{achievement_id}",
                )
                inserted = await conn.fetchval("""
                    INSERT INTO sakura_achievement_unlocks (guild_id, user_id, achievement_id)
                    VALUES ($1, $2, $3) ON CONFLICT DO NOTHING
                    RETURNING achievement_id
                """, guild_id, user_id, achievement_id)
                if inserted:
                    ordinal = await conn.fetchval("""
                        SELECT COUNT(*) FROM sakura_achievement_unlocks
                        WHERE guild_id = $1 AND achievement_id = $2
                    """, guild_id, achievement_id)
        if ordinal is not None:
            await self._send_unlock_notice(guild_id, user_id, achievement_id, ordinal)
            await self._sync_winner_role(guild_id)

    async def check_rank_achievements(self, guild_id: int, user_id: int, kind: str, level: int):
        """Unlock achievements for each text or voice rank reached by a user."""
        if not await self._is_enabled(guild_id):
            return
        milestones = TEXT_RANK_MILESTONES if kind == "text" else VC_RANK_MILESTONES
        for required_level, achievement_id in milestones.items():
            if level >= required_level:
                await self._unlock(guild_id, user_id, achievement_id)

    @app_commands.command(name="achievement_sync_ranks", description="既存のテキスト・VCランクを実績へ一括反映します")
    @app_commands.guild_only()
    @admin_or_owner()
    async def achievement_sync_ranks(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
            return
        if not await self._is_enabled(guild.id):
            await interaction.response.send_message(
                "実績機能がOFFです。先に `/setting achievement enabled:true` で有効にしてください。",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        newly_unlocked: list[tuple[int, str]] = []
        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                for table, level_column, milestones in (
                    ("user_levels", "level", TEXT_RANK_MILESTONES),
                    ("vc_user_levels", "vc_level", VC_RANK_MILESTONES),
                ):
                    rows = await conn.fetch(
                        f"SELECT user_id, {level_column} AS level FROM {table} WHERE guild_id=$1",
                        guild.id,
                    )
                    for row in rows:
                        level = row["level"] or 1
                        for required_level, achievement_id in milestones.items():
                            if level >= required_level:
                                inserted = await conn.fetchval("""
                                    INSERT INTO sakura_achievement_unlocks (guild_id, user_id, achievement_id)
                                    VALUES ($1, $2, $3) ON CONFLICT DO NOTHING RETURNING achievement_id
                                """, guild.id, row["user_id"], achievement_id)
                                if inserted:
                                    newly_unlocked.append((row["user_id"], achievement_id))

        if newly_unlocked:
            await self._sync_winner_role(guild.id)
            channel_notice_sent = await self._send_bulk_rank_sync_notice(
                guild.id, newly_unlocked
            )
        else:
            channel_notice_sent = False
        await interaction.followup.send(
            f"ランク実績の一括反映が完了しました。新たに解除した実績: **{len(newly_unlocked)}件**。"
            + ("指定チャンネルへまとめて通知しました。" if channel_notice_sent else
               "指定チャンネルへ通知できませんでした。チャンネル設定とBotの送信権限を確認してください。" if newly_unlocked else
               "新たに反映する実績はありませんでした。"),
            ephemeral=True,
        )

    async def _send_bulk_rank_sync_notice(
        self, guild_id: int, unlocks: list[tuple[int, str]]
    ) -> bool:
        settings = self.bot.get_cog("SettingsCog")
        if not settings:
            return False
        config = await settings.get_achievement_config(guild_id)
        channel_id = config.get("channel_id")
        if not channel_id:
            return False
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                logger.exception("実績一括通知先を取得できません: %s", channel_id)
                return False
        if not hasattr(channel, "send"):
            return False

        by_achievement: dict[str, list[int]] = {}
        for user_id, achievement_id in unlocks:
            by_achievement.setdefault(achievement_id, []).append(user_id)

        try:
            for achievement_id, user_ids in by_achievement.items():
                title, condition, emoji = ACHIEVEMENTS[achievement_id]
                prefix = f"*達成条件：{condition}*\n\n**達成者 ({len(user_ids)}人)**\n"
                chunks: list[str] = []
                current = prefix
                for user_id in user_ids:
                    line = f"<@{user_id}>\n"
                    if len(current) + len(line) > 3500 and current != prefix:
                        chunks.append(current.rstrip())
                        current = prefix
                    current += line
                chunks.append(current.rstrip())

                for index, description in enumerate(chunks, start=1):
                    embed = discord.Embed(
                        title=f"{emoji} {title}（ランク実績の一括反映）",
                        description=description,
                        color=discord.Color.gold(),
                    )
                    embed.set_footer(
                        text=f"この実績の新規解除 {len(user_ids)}人 | {index}/{len(chunks)}"
                    )
                    await channel.send(
                        embed=embed,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
        except discord.HTTPException:
            logger.exception("実績ランク一括通知の送信に失敗しました (guild=%s)", guild_id)
            return False
        return True

    async def _sync_winner_role(self, guild_id: int):
        settings = self.bot.get_cog("SettingsCog")
        guild = self.bot.get_guild(guild_id)
        if not settings or not guild:
            return
        config = await settings.get_achievement_config(guild_id)
        role_id = config.get("winner_role_id")
        role = guild.get_role(role_id) if role_id else None
        if role is None:
            return
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT user_id, COUNT(*) AS total FROM sakura_achievement_unlocks
                WHERE guild_id=$1 GROUP BY user_id ORDER BY total DESC
            """, guild_id)
        top_count = rows[0]["total"] if rows else 0
        winners = {row["user_id"] for row in rows if row["total"] == top_count} if top_count else set()
        try:
            for member in guild.members:
                has_role = role in member.roles
                should_have = member.id in winners
                if should_have and not has_role:
                    await member.add_roles(role, reason="実績獲得数ランキング上位")
                elif has_role and not should_have:
                    await member.remove_roles(role, reason="実績獲得数ランキング更新")
        except discord.HTTPException:
            logger.exception("実績1位ロールの更新に失敗しました (guild=%s)", guild_id)

    async def _increment(self, guild_id: int, user_id: int, column: str, amount: int = 1) -> int:
        if column not in {"grass_count", "quick_changes", "shared_count"}:
            raise ValueError("Unsupported achievement counter")
        async with self.db_pool.acquire() as conn:
            value = await conn.fetchval(f"""
                INSERT INTO achievement_stats (guild_id, user_id, {column}) VALUES ($1, $2, $3)
                ON CONFLICT (guild_id, user_id) DO UPDATE
                SET {column} = achievement_stats.{column} + EXCLUDED.{column}
                RETURNING {column}
            """, guild_id, user_id, amount)
        return value

    async def record_omikuji(self, guild_id: int, user_id: int, is_bad: bool, is_study: bool = False):
        await self._record_random_streak(guild_id, user_id, "omikuji", is_bad, "unlucky_streak")
        if is_study and await self._is_enabled(guild_id):
            if await self._increment(guild_id, user_id, "study_omikuji_count") >= 5:
                await self._unlock(guild_id, user_id, "study_omikuji")

    async def record_d100(self, guild_id: int, user_id: int, is_critical: bool):
        await self._record_random_streak(guild_id, user_id, "d100", is_critical, "lucky_streak")

    async def record_d100_fumble(self, guild_id: int, user_id: int, result: int):
        await self._record_random_streak(
            guild_id, user_id, "d100_fumble", 96 <= result <= 100, "dice_hater"
        )

    async def _record_random_streak(
        self, guild_id: int, user_id: int, kind: str, hit: bool, achievement_id: str
    ):
        if not await self._is_enabled(guild_id):
            return
        async with self.db_pool.acquire() as conn:
            streak = await conn.fetchval("""
                INSERT INTO achievement_random_streaks (guild_id, user_id, kind, streak)
                VALUES ($1, $2, $3, CASE WHEN $4 THEN 1 ELSE 0 END)
                ON CONFLICT (guild_id, user_id, kind) DO UPDATE
                SET streak = CASE WHEN $4 THEN achievement_random_streaks.streak + 1 ELSE 0 END
                RETURNING streak
            """, guild_id, user_id, kind, hit)
        if streak >= 2:
            await self._unlock(guild_id, user_id, achievement_id)

    async def _is_enabled(self, guild_id: int) -> bool:
        settings = self.bot.get_cog("SettingsCog")
        if settings:
            return await settings.is_feature_enabled(guild_id, "achievements")
        return False

    async def _observe_dice_result(self, message: discord.Message):
        guild_id = message.guild.id
        content = message.content + "\n" + "\n".join(
            embed.description or "" for embed in message.embeds
        )
        number = self._extract_dice_number(content)
        if message.author.bot:
            if number is None:
                return
            roller_id = None
            if isinstance(message.reference, discord.MessageReference):
                if isinstance(message.reference.resolved, discord.Message):
                    roller_id = message.reference.resolved.author.id
                elif message.reference.message_id:
                    roller_id = self.message_owners.get(message.reference.message_id)
            if roller_id is not None:
                await self.record_dice_number(guild_id, roller_id, number)
            return

        guess = message.content.strip()
        previous = self.last_dice_result.get(guild_id)
        if guess.isdigit():
            self.last_dice_result.pop(guild_id, None)
            if previous and previous[0] != message.author.id and int(guess) == previous[1]:
                await self._unlock(guild_id, previous[0], "number_magic")
                await self._unlock(guild_id, message.author.id, "number_magic")
            return
        if number is not None:
            await self.record_dice_number(guild_id, message.author.id, number)
            return
        # A roll command is only a request; its result arrives in the Bot's reply.
        if re.search(r"(?:\b\d{1,2}d\d{1,6}\b|\bccb\b)", message.content, re.I):
            return
        self.last_dice_result.pop(guild_id, None)

    @staticmethod
    def _extract_dice_number(content: str) -> int | None:
        if not re.search(r"(?:\b\d{1,2}d\d{1,6}\b|\bccb\b|ダイス|サイコロ)", content, re.I):
            return None
        result = re.search(r"\[(\d{1,5})\]", content)
        if result:
            return int(result.group(1))
        bold_results = re.findall(r"➔\s*\*\*(\d{1,5})\*\*", content)
        if bold_results:
            return int(bold_results[-1])
        expression_result = re.search(
            r"\b\d{1,2}d\d{1,6}\b\s*(?:=|:|→|➔)\s*(\d{1,5})", content, re.I
        )
        return int(expression_result.group(1)) if expression_result else None

    async def record_dice_number(self, guild_id: int, user_id: int, number: int):
        if not await self._is_enabled(guild_id):
            return
        previous = self.last_dice_result.get(guild_id)
        if previous and previous[0] != user_id and previous[1] == number:
            await self._unlock(guild_id, previous[0], "number_magic")
            await self._unlock(guild_id, user_id, "number_magic")
        self.last_dice_result[guild_id] = (user_id, number)

    async def _record_daily_activity(self, guild_id: int, user_id: int, day):
        async with self.db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO achievement_user_days (guild_id, user_id, day)
                VALUES ($1, $2, $3) ON CONFLICT DO NOTHING
            """, guild_id, user_id, day)
            days = await conn.fetch("""
                SELECT day FROM achievement_user_days
                WHERE guild_id=$1 AND user_id=$2 AND day <= $3
                ORDER BY day DESC LIMIT 100
            """, guild_id, user_id, day)
        streak = 0
        expected = day
        for row in days:
            if row["day"] != expected:
                break
            streak += 1
            expected -= timedelta(days=1)
        for milestone, achievement_id in ((7, "streak_7"), (30, "streak_30"), (100, "streak_100")):
            if streak >= milestone:
                await self._unlock(guild_id, user_id, achievement_id)

    def _start_flag_timer(self, guild_id: int, user_id: int, started_at: datetime):
        key = (guild_id, user_id)
        old_task = self.flag_tasks.pop(key, None)
        if old_task:
            old_task.cancel()

        async def check_flag():
            try:
                await asyncio.sleep(1800)
                guild = self.bot.get_guild(guild_id)
                member = guild.get_member(user_id) if guild else None
                stayed_active = self.last_chat_activity.get(key, started_at) > started_at
                stayed_in_voice = bool(member and member.voice and member.voice.channel)
                if await self._is_enabled(guild_id) and (stayed_active or stayed_in_voice):
                    await self._unlock(guild_id, user_id, "flag_recovery")
            except asyncio.CancelledError:
                pass
            finally:
                if self.flag_tasks.get(key) is asyncio.current_task():
                    self.flag_tasks.pop(key, None)

        self.flag_tasks[key] = asyncio.create_task(check_flag())

    async def _send_unlock_notice(
        self, guild_id: int, user_id: int, achievement_id: str, ordinal: int
    ):
        settings = self.bot.get_cog("SettingsCog")
        if not settings:
            return
        config = await settings.get_achievement_config(guild_id)
        if not config["enabled"] or not config["channel_id"]:
            return

        channel = self.bot.get_channel(config["channel_id"])
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(config["channel_id"])
            except discord.HTTPException:
                logger.exception("実績通知先チャンネルを取得できません: %s", config["channel_id"])
                return
        if not hasattr(channel, "send"):
            return

        title, condition, emoji = ACHIEVEMENTS[achievement_id]
        member = self.bot.get_guild(guild_id)
        user = member.get_member(user_id) if member else None
        mention = user.mention if user else f"<@{user_id}>"
        embed = discord.Embed(
            title=f"{emoji} 実績解除：{title}",
            description=f"{mention}\n*達成条件：{condition}*",
            color=discord.Color.gold(),
        )
        avatar_url = user.display_avatar.url if user else self.bot.user.display_avatar.url
        embed.set_thumbnail(url=avatar_url)
        guild = self.bot.get_guild(guild_id)
        member_count = sum(not member.bot for member in guild.members) if guild and guild.members else 0
        percentage = ordinal / member_count * 100 if member_count else 0
        embed.add_field(name="取得率", value=f"{percentage:.1f}%", inline=True)
        embed.set_footer(text=f"このサーバーで{ordinal}人目の達成者")
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("実績解除通知の送信に失敗しました (guild=%s)", guild_id)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or not await self._is_enabled(message.guild.id):
            return
        guild_id, user_id = message.guild.id, message.author.id
        self.message_owners[message.id] = user_id
        now_utc = message.created_at.replace(tzinfo=timezone.utc) if message.created_at.tzinfo is None else message.created_at
        self.last_chat_activity[(guild_id, user_id)] = now_utc
        await self._observe_dice_result(message)
        if message.author.bot:
            return
        await self._record(guild_id, user_id, "message")

        local_time = now_utc.astimezone(ZoneInfo("Asia/Tokyo"))
        content = message.content
        stripped = content.strip()
        if stripped and len(stripped) <= 2:
            await self._unlock(guild_id, user_id, "minimalist")
        if stripped == "あ":
            await self._unlock(guild_id, user_id, "ah")
        if len(content) == 140:
            await self._unlock(guild_id, user_id, "pro_tweeter")
        if "やったー" in content:
            await self._unlock(guild_id, user_id, "yatta")

        image_extensions = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".heic")
        image_count = sum(
            1 for attachment in message.attachments
            if (attachment.content_type or "").startswith("image/")
            or attachment.filename.lower().endswith(image_extensions)
        )
        if image_count >= 10:
            await self._unlock(guild_id, user_id, "photographer")

        previous_message = self.recent_guild_messages.get(guild_id)
        if previous_message and previous_message[0] != user_id:
            delay = abs((now_utc - previous_message[1]).total_seconds())
            if delay <= 1:
                await self._unlock(guild_id, previous_message[0], "simultaneous_chat")
                await self._unlock(guild_id, user_id, "simultaneous_chat")
        self.recent_guild_messages[guild_id] = (user_id, now_utc)

        if len(stripped) >= 10:
            text_key = (guild_id, stripped)
            previous_text = self.recent_exact_texts.get(text_key)
            if previous_text and previous_text[0] != user_id and (now_utc - previous_text[1]).total_seconds() <= 300:
                await self._unlock(guild_id, previous_text[0], "same_text_10")
                await self._unlock(guild_id, user_id, "same_text_10")
            self.recent_exact_texts[text_key] = (user_id, now_utc)
            if len(self.recent_exact_texts) > 2000:
                cutoff = now_utc - timedelta(minutes=5)
                self.recent_exact_texts = {
                    key: value for key, value in self.recent_exact_texts.items()
                    if value[1] >= cutoff
                }

        if local_time.month == 1 and local_time.day == 1 and local_time.hour == 0 and local_time.minute == 0 and local_time.second < 60 and any(
            phrase in content for phrase in ("あけおめ", "あけましておめでとうございます")
        ):
            await self._unlock(guild_id, user_id, "new_year_rta")
        if (local_time.hour in (3, 13, 23) and local_time.minute == 34) or re.search(r"334", content):
            await self._unlock(guild_id, user_id, "hanshin_334")
        if 2 <= local_time.hour < 4:
            await self._unlock(guild_id, user_id, "night_owl")
        if 5 <= local_time.hour < 7 and "おはよう" in message.content:
            await self._unlock(guild_id, user_id, "morning_greeting")
        if local_time.month == 1 and local_time.day == 1 and local_time.hour == 0:
            await self._unlock(guild_id, user_id, "new_year")
        if (local_time.minute == 0 and local_time.second == 0) or local_time.hour == local_time.minute:
            await self._unlock(guild_id, user_id, "perfect_time")
        if local_time.hour == 3 and local_time.minute == 33:
            await self._unlock(guild_id, user_id, "secret_midnight")
        if local_time.month == 4 and local_time.day == 1 and any(
            word in message.content for word in ("嘘", "エイプリルフール")
        ):
            await self._unlock(guild_id, user_id, "april_fools")
        if len(message.content) >= 120:
            await self._unlock(guild_id, user_id, "long_message")

        if any(word in message.content for word in ("寝る", "落ちる")):
            self._start_flag_timer(guild_id, user_id, now_utc)

        grass = message.content.lower().count("w") + message.content.count("草")
        if grass:
            grass_total = await self._increment(guild_id, user_id, "grass_count", grass)
            if grass_total >= 100:
                await self._unlock(guild_id, user_id, "grass_100")

        shared = bool(re.search(r"https?://\S+", message.content, re.I)) or any(
            attachment.content_type and attachment.content_type.startswith(("image/", "video/"))
            for attachment in message.attachments
        )
        if shared and await self._increment(guild_id, user_id, "shared_count") >= 100:
            await self._unlock(guild_id, user_id, "link_delivery")

        custom_emoji_ids = {
            int(match.group(1)) for match in CUSTOM_EMOJI_RE.finditer(message.content)
        }
        if custom_emoji_ids:
            async with self.db_pool.acquire() as conn:
                await conn.executemany("""
                    INSERT INTO achievement_custom_emoji_use (guild_id, user_id, emoji_id)
                    VALUES ($1, $2, $3) ON CONFLICT DO NOTHING
                """, [(guild_id, user_id, emoji_id) for emoji_id in custom_emoji_ids])
                used_emoji_ids = {
                    row["emoji_id"] for row in await conn.fetch(
                        "SELECT emoji_id FROM achievement_custom_emoji_use WHERE guild_id=$1 AND user_id=$2",
                        guild_id, user_id,
                    )
                }
            server_emoji_ids = {emoji.id for emoji in message.guild.emojis}
            if server_emoji_ids and server_emoji_ids <= used_emoji_ids:
                await self._unlock(guild_id, user_id, "emoji_complete")

        if message.reference and isinstance(message.reference.resolved, discord.Message):
            reply_delay = (now_utc - message.reference.resolved.created_at).total_seconds()
            if 0 <= reply_delay <= 1:
                await self._unlock(guild_id, user_id, "quick_reply")

        async with self.db_pool.acquire() as conn:
            previous = await conn.fetchval(
                "SELECT last_message_at FROM achievement_stats WHERE guild_id=$1 AND user_id=$2",
                guild_id, user_id,
            )
            await conn.execute("""
                INSERT INTO achievement_stats (guild_id, user_id, last_message_at)
                VALUES ($1, $2, $3)
                ON CONFLICT (guild_id, user_id) DO UPDATE SET last_message_at = EXCLUDED.last_message_at
            """, guild_id, user_id, now_utc)
        if previous and (now_utc - previous).total_seconds() >= 30 * 86400:
            await self._unlock(guild_id, user_id, "time_traveler")

        await self._record_daily_activity(guild_id, user_id, local_time.date())

        textless = (
            not message.content.strip() and bool(message.attachments or message.stickers)
        ) or is_emoji_only(message.content)
        async with self.db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO achievement_daily_posts (guild_id, user_id, day, textless)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (guild_id, user_id, day) DO UPDATE
                SET textless = achievement_daily_posts.textless AND EXCLUDED.textless
            """, guild_id, user_id, local_time.date(), textless)
            dates = await conn.fetch("""
                SELECT day FROM achievement_daily_posts
                WHERE guild_id=$1 AND user_id=$2 AND textless AND day <= $3
                ORDER BY day DESC LIMIT 10
            """, guild_id, user_id, local_time.date())
        streak = 0
        expected = local_time.date()
        for row in dates:
            if row["day"] != expected:
                break
            streak += 1
            expected -= timedelta(days=1)
        if streak >= 10:
            await self._unlock(guild_id, user_id, "textless_10_days")

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if (
            before.guild and not before.author.bot and after.edited_at
            and (after.edited_at - before.created_at).total_seconds() <= 5
        ):
            await self._count_quick_change(before.guild.id, before.author.id)

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.guild and not message.author.bot:
            age = (discord.utils.utcnow() - message.created_at).total_seconds()
            if age <= 5:
                await self._count_quick_change(message.guild.id, message.author.id)

    async def _count_quick_change(self, guild_id: int, user_id: int):
        if not await self._is_enabled(guild_id):
            return
        if await self._increment(guild_id, user_id, "quick_changes") >= 10:
            await self._unlock(guild_id, user_id, "quick_changes_10")

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if (
            isinstance(error, commands.CommandNotFound)
            and ctx.guild and not ctx.author.bot
            and await self._is_enabled(ctx.guild.id)
        ):
            await self._unlock(ctx.guild.id, ctx.author.id, "unknown_command")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if (
            payload.guild_id
            and payload.member
            and not payload.member.bot
            and await self._is_enabled(payload.guild_id)
        ):
            await self._record(payload.guild_id, payload.user_id, "reaction")
            today = discord.utils.utcnow().astimezone(ZoneInfo("Asia/Tokyo")).date()
            daily_complete = False
            async with self.db_pool.acquire() as conn:
                added = await conn.fetchval("""
                    INSERT INTO achievement_daily_reactions (guild_id, user_id, day, message_id)
                    VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING RETURNING message_id
                """, payload.guild_id, payload.user_id, today, payload.message_id)
                if added:
                    distinct = await conn.fetchval("""
                        SELECT COUNT(*) FROM achievement_daily_reactions
                        WHERE guild_id=$1 AND user_id=$2 AND day=$3
                    """, payload.guild_id, payload.user_id, today)
                    daily_complete = distinct >= 20
            if daily_complete:
                await self._unlock(payload.guild_id, payload.user_id, "daily_reactions_20")

            message_owner_id = self.message_owners.get(payload.message_id)
            if message_owner_id is None:
                channel = self.bot.get_channel(payload.channel_id)
                if channel is None:
                    try:
                        channel = await self.bot.fetch_channel(payload.channel_id)
                    except discord.HTTPException:
                        return
                if not hasattr(channel, "fetch_message"):
                    return
                try:
                    reacted_message = await channel.fetch_message(payload.message_id)
                except discord.HTTPException:
                    return
                if reacted_message.author.bot:
                    return
                message_owner_id = reacted_message.author.id
                self.message_owners[payload.message_id] = message_owner_id
            if message_owner_id:
                emoji_key = (
                    f"custom:{payload.emoji.id}" if payload.emoji.id else f"unicode:{payload.emoji.name}"
                )
                async with self.db_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO achievement_message_reactions (guild_id, user_id, message_id, emoji_key)
                        VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING
                    """, payload.guild_id, message_owner_id, payload.message_id, emoji_key)
                    colors = await conn.fetchval("""
                        SELECT COUNT(*) FROM achievement_message_reactions
                        WHERE guild_id=$1 AND user_id=$2 AND message_id=$3
                    """, payload.guild_id, message_owner_id, payload.message_id)
                if colors >= 7:
                    await self._unlock(payload.guild_id, message_owner_id, "rainbow_reactions")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ):
        if member.bot or not await self._is_enabled(member.guild.id):
            return
        key = (member.guild.id, member.id)
        if before.channel == after.channel:
            return
        session = self.voice_sessions.pop(key, None)
        if session:
            joined_at, _channel_id, task = session
            task.cancel()
            elapsed = (discord.utils.utcnow() - joined_at).total_seconds()
            if elapsed <= 5:
                await self._unlock(member.guild.id, member.id, "quick_exit")
        if after.channel:
            local_day = discord.utils.utcnow().astimezone(ZoneInfo("Asia/Tokyo"))
            if local_day.month == 12 and local_day.day == 25:
                await self._unlock(member.guild.id, member.id, "christmas_voice")
            joined_at = discord.utils.utcnow()
            task = asyncio.create_task(self._check_solo_voice(member.guild.id, member.id, after.channel.id))
            self.voice_sessions[key] = (joined_at, after.channel.id, task)

    async def _check_solo_voice(self, guild_id: int, user_id: int, channel_id: int):
        try:
            await asyncio.sleep(600)
            guild = self.bot.get_guild(guild_id)
            channel = guild.get_channel(channel_id) if guild else None
            if (
                channel and len(channel.members) == 1 and channel.members[0].id == user_id
                and await self._is_enabled(guild_id)
            ):
                await self._unlock(guild_id, user_id, "solo_voice_10m")
        except asyncio.CancelledError:
            pass

    @app_commands.command(name="achievement_ranking", description="実績の獲得数ランキングを表示します")
    async def achievement_ranking(self, interaction: discord.Interaction):
        if interaction.guild_id is None:
            await interaction.response.send_message("サーバー内で使ってください。", ephemeral=True)
            return
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT user_id, COUNT(*) AS total, MIN(unlocked_at) AS first_unlocked
                FROM sakura_achievement_unlocks WHERE guild_id=$1
                GROUP BY user_id ORDER BY total DESC, first_unlocked ASC
            """, interaction.guild_id)
        if not rows:
            description = "まだ実績を獲得したメンバーはいません。"
        else:
            medals = ("🥇", "🥈", "🥉")
            ranking_lines = [
                f"{medals[i] if i < 3 else f'{i + 1}.'} <@{row['user_id']}> — **{row['total']} / {len(ACHIEVEMENTS)}**"
                for i, row in enumerate(rows)
            ]
            description = "\n".join(ranking_lines[:10])
        embed = discord.Embed(title="🏆 実績獲得数ランキング", description=description, color=discord.Color.gold())
        view = ShowLowerRanking(
            ranking_lines[10:], "🏆 実績獲得数ランキング（11位以下）"
        ) if rows and len(ranking_lines) > 10 else None
        await interaction.response.send_message(embed=embed, view=view)

    @app_commands.command(name="achievement_role", description="実績数1位ロールを作成して自動付与します")
    @app_commands.guild_only()
    @admin_or_owner(manage_guild=True)
    async def achievement_role(self, interaction: discord.Interaction):
        guild = interaction.guild
        settings = self.bot.get_cog("SettingsCog")
        if guild is None or settings is None:
            await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        config = await settings.get_achievement_config(guild.id)
        current = guild.get_role(config.get("winner_role_id")) if config.get("winner_role_id") else None
        if current:
            await self._sync_winner_role(guild.id)
            await interaction.followup.send(
                f"実績1位ロール {current.mention} は設定済みです。既存のロールを再利用します。",
                ephemeral=True,
            )
            return
        bot_member = guild.me
        if bot_member is None or not bot_member.guild_permissions.manage_roles:
            await interaction.followup.send(
                "Botに「ロールの管理」権限を付与してから実行してください。", ephemeral=True
            )
            return
        try:
            role = await guild.create_role(
                name="実績ランキング1位", color=discord.Color.gold(),
                reason=f"実行者: {interaction.user} ({interaction.user.id})",
            )
            await settings._upsert(guild.id, achievement_winner_role_id=role.id)
            await self._sync_winner_role(guild.id)
        except discord.HTTPException:
            logger.exception("実績1位ロールの作成に失敗しました (guild=%s)", guild.id)
            await interaction.followup.send(
                "ロールを作成できませんでした。Botのロール管理権限とロール位置を確認してください。",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            f"🏆 {role.mention} を作成しました。実績数が最多のメンバーに自動で付与し、首位が変わると付け替えます。",
            ephemeral=True,
        )

    @app_commands.command(name="achievement_grant", description="メンバーに実績を補填付与します（管理者・Botオーナー専用）")
    @app_commands.guild_only()
    @admin_or_owner()
    @app_commands.describe(
        achievement_id="付与する実績（入力して候補を検索）",
        members="対象メンバーのメンションまたはID。複数はカンマ・空白区切り",
    )
    async def achievement_grant(
        self, interaction: discord.Interaction, achievement_id: str, members: str
    ):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
            return
        if achievement_id not in ACHIEVEMENTS:
            await interaction.response.send_message("実績が見つかりません。候補から選んでください。", ephemeral=True)
            return

        matches = re.findall(r"<@!?(\d{15,22})>|(?<!\d)(\d{15,22})(?!\d)", members)
        cleaned = re.sub(r"<@!?\d{15,22}>|(?<!\d)\d{15,22}(?!\d)", " ", members)
        if not matches or cleaned.strip(" ,\t\r\n"):
            await interaction.response.send_message(
                "対象はメンションまたはユーザーIDで指定してください。複数人はカンマか空白で区切れます。",
                ephemeral=True,
            )
            return
        user_ids = list(dict.fromkeys(int(mention_id or raw_id) for mention_id, raw_id in matches))
        if len(user_ids) > 25:
            await interaction.response.send_message("一度に指定できるのは25人までです。", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        target_members = []
        missing_ids = []
        for user_id in user_ids:
            target = guild.get_member(user_id)
            if target is None:
                try:
                    target = await guild.fetch_member(user_id)
                except discord.NotFound:
                    missing_ids.append(user_id)
                    continue
                except discord.HTTPException:
                    await interaction.followup.send(
                        "メンバー情報を取得できませんでした。", ephemeral=True
                    )
                    return
            if not target.bot:
                target_members.append(target)
        if not target_members:
            await interaction.followup.send(
                "指定された中に付与対象のメンバーがいません。Botアカウントには実績を付与できません。",
                ephemeral=True,
            )
            return

        settings = self.bot.get_cog("SettingsCog")
        config = await settings.get_achievement_config(guild.id) if settings else {}
        channel_id = config.get("channel_id")
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is None and channel_id:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                channel = None
        if channel is None or not hasattr(channel, "send"):
            await interaction.followup.send(
                "補填通知を送るチャンネルが未設定か、取得できません。先に `/setting achievement channel` で指定してください。",
                ephemeral=True,
            )
            return

        newly_granted = []
        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                for target in target_members:
                    inserted = await conn.fetchval("""
                        INSERT INTO sakura_achievement_unlocks (guild_id, user_id, achievement_id)
                        VALUES ($1, $2, $3) ON CONFLICT DO NOTHING
                        RETURNING user_id
                    """, guild.id, target.id, achievement_id)
                    if inserted:
                        newly_granted.append(target)

        if not newly_granted:
            await interaction.followup.send("指定したメンバーは全員その実績を解除済みです。", ephemeral=True)
            return

        title, condition, emoji = ACHIEVEMENTS[achievement_id]
        embed = discord.Embed(
            title=f"{emoji} 実績解除 (補填)：{title}",
            description=(
                f"*達成条件：{condition}*\n\n"
                f"**補填対象 ({len(newly_granted)}人)**\n"
                + "\n".join(target.mention for target in newly_granted)
            ),
            color=discord.Color.gold(),
        )
        embed.set_footer(text=f"実施者: {interaction.user}")
        embed.set_thumbnail(url=newly_granted[0].display_avatar.url)
        try:
            await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            logger.exception("補填実績通知の送信に失敗しました (guild=%s)", guild.id)
            await interaction.followup.send(
                f"{len(newly_granted)}人に実績を付与しましたが、通知を送信できませんでした。",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"{len(newly_granted)}人に実績を補填付与し、{channel.mention}へまとめて通知しました。"
                + (f" 対象外のID: {', '.join(map(str, missing_ids))}" if missing_ids else ""),
                ephemeral=True,
            )
        await self._sync_winner_role(guild.id)

    @achievement_grant.autocomplete("achievement_id")
    async def achievement_grant_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        query = current.casefold()
        return [
            app_commands.Choice(name=title, value=achievement_id)
            for achievement_id, (title, _condition, _emoji) in ACHIEVEMENTS.items()
            if query in title.casefold() or query in achievement_id.casefold()
        ][:25]

    @app_commands.command(name="achievement", description="実績や音ゲータグの獲得状況を表示します")
    @app_commands.guild_only()
    @app_commands.describe(member="実績・音ゲー関連実績を見るメンバー（省略するとサーバー全体）")
    async def achievements(self, interaction: discord.Interaction, member: discord.Member | None = None):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("サーバー内で使ってください。", ephemeral=True)
            return
        async with self.db_pool.acquire() as conn:
            global_rows = await conn.fetch("""
                SELECT achievement_id, COUNT(*) AS achievers
                FROM sakura_achievement_unlocks WHERE guild_id=$1
                GROUP BY achievement_id
            """, guild.id)
            member_rows = []
            stats = None
            if member:
                member_rows = await conn.fetch("""
                    SELECT achievement_id FROM sakura_achievement_unlocks
                    WHERE guild_id=$1 AND user_id=$2
                """, guild.id, member.id)
                stats = await conn.fetchrow("""
                    SELECT messages, reactions FROM achievement_stats
                    WHERE guild_id=$1 AND user_id=$2
                """, guild.id, member.id)
            if member:
                tag_rows = await conn.fetch("""
                    SELECT tag_id, 0 AS achievers FROM sakura_music_tag_unlocks
                    WHERE guild_id=$1 AND user_id=$2
                """, guild.id, member.id)
            else:
                tag_rows = await conn.fetch("""
                    SELECT tag_id, COUNT(*) AS achievers FROM sakura_music_tag_unlocks
                    WHERE guild_id=$1 GROUP BY tag_id
                """, guild.id)

        server_achievers = {row["achievement_id"]: row["achievers"] for row in global_rows}
        member_unlocked = {row["achievement_id"] for row in member_rows}
        achievement_entries = []
        for achievement_id, (title, condition, emoji) in ACHIEVEMENTS.items():
            achievers = server_achievers.get(achievement_id, 0)
            achieved = achievement_id in member_unlocked if member else achievers > 0
            known = achievers > 0
            if achieved:
                line = (
                    f"{emoji} 🔓 **{title}** — {condition}"
                    if member else
                    f"{emoji} 🏅 **{title}** — {condition}（達成者 {achievers}人）"
                )
            elif achievement_id == "secret_midnight" and not known:
                line = "🕵️ 🔒 **？？？** — 条件はシークレット"
            else:
                line = f"{emoji} 🔒 **{title}** — 達成条件: ？？？"
            achievement_entries.append({
                "line": line,
                "achieved": achieved,
                "known": known,
            })

        achievement_fields = []
        progress = len(member_unlocked) if member else len(server_achievers)
        achievement_fields.append(("達成数", f"{progress} / {len(ACHIEVEMENTS)}"))
        if member:
            achievement_fields.extend([
                ("メッセージ", f"{stats['messages'] if stats else 0:,}件"),
                ("リアクション", f"{stats['reactions'] if stats else 0:,}回"),
            ])
        achievement_dataset = {
            "entries": achievement_entries,
            "title": f"🏅 {member.display_name}の実績" if member else f"🏅 {guild.name}の実績",
            "color": discord.Color.gold(),
            "fields": achievement_fields,
            "thumbnail": member.display_avatar.url if member else (guild.icon.url if guild.icon else None),
        }

        tag_achievers = {row["tag_id"]: row["achievers"] for row in tag_rows}
        tag_entries = []
        for tag_id, (title, condition, emoji) in MUSIC_TAGS.items():
            achievers = tag_achievers.get(tag_id, 0)
            achieved = tag_id in tag_achievers
            is_hidden_tag = tag_id == "folern_full"
            known = (achieved if member else achievers > 0) if is_hidden_tag else True
            line = (
                (
                    f"🔓 {emoji} **{title}** — {condition}"
                    if member else
                    f"🏅 {emoji} **{title}** — {condition}（達成者 {achievers}人）"
                )
                if achieved else
                f"🔒 🎼 **？？？** — 条件はシークレット"
                if is_hidden_tag and not known else
                f"🔒 {emoji} **{title}** — 未達成"
            )
            tag_entries.append({"line": line, "achieved": achieved, "known": known})
        tag_progress = sum(count > 0 for count in tag_achievers.values()) if not member else len(tag_achievers)
        music_tag_dataset = {
            "entries": tag_entries,
            "title": (
                f"🎵 {member.display_name}の音ゲー関連実績"
                if member else f"🎵 {guild.name}の音ゲー関連実績"
            ),
            "color": discord.Color.from_rgb(255, 105, 180),
            "fields": [("達成数", f"{tag_progress} / {len(MUSIC_TAGS)}")],
            "thumbnail": member.display_avatar.url if member else (guild.icon.url if guild.icon else None),
        }

        view = AchievementPaginator(
            {"achievements": achievement_dataset, "music_tags": music_tag_dataset},
            interaction.user.id,
        )
        await interaction.response.send_message(
            embed=view.make_embed(), view=view, ephemeral=True
        )
        view.message = await interaction.original_response()


async def setup(bot: commands.Bot):
    await bot.add_cog(AchievementsCog(bot))
