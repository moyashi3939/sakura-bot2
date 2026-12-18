"""Music-game title collection based on messages."""

from __future__ import annotations

import logging
import re
import unicodedata

import discord
from discord.ext import commands

from utils.db import get_pool

logger = logging.getLogger(__name__)

MUSIC_TAGS = {
    "official_washer": ("公認洗濯機", "「maimai」を含むメッセージを送信する", "🧺"),
    "maimai_washer": ("maimai?", "「洗濯機」を含むメッセージを送信する", "🫧"),
    "gekimai": (
        "ゲキチュウマイ！！！",
        "「オンゲキ」「CHUNITHM（チュウニズム）」「maimai」のいずれかを含むメッセージを送信する",
        "🎮",
    ),
    "folern": ("folern", "「ｺﾝｽｨｰﾔ」を含むメッセージを送信する", "🎤"),
    "rhythm_anthem": (
        "音ゲー国歌斉唱",
        "「ズォールヒ」または「ｽﾞｫｰﾙﾋ」を含むメッセージを送信する",
        "🎶",
    ),
    "folern_full": ("folern完全詠唱", "ｺﾝｽｨｰﾔの歌詞を一通り送信する", "🎼"),
    "saitama_meal": ("今日のご飯は？", "「さいたま2000」を含むメッセージを送信する", "🍚"),
    "xi_deleted": (
        "やっぱxi・削除なんだよね",
        "指定された2曲の組み合わせを同じメッセージに含める（一般的な略称も可）",
        "🎹",
    ),
}

XI_SONG_PAIRS = (
    (
        ("ultimatebeam", "アルティメットビーム", "アルビ", "utb"),
        ("怪獣になりたい", "怪獣なりたい", "怪獣", "かいじゅうになりたい"),
    ),
    (
        ("xaleidscopix", "カレイドスコーピックス", "カレイドスコープ", "カレイド"),
        ("pandoraparadoxxx", "パンドラパラドックス", "パンドラ"),
    ),
)

# NFKCで半角カナをそろえ、歌詞中の装飾的な「w」や記号を無視して判定する。
FOLERN_LYRIC_MARKERS = (
    "ﾚｯwﾄｩ",
    "ﾊwﾘｰwwﾃﾞｨ",
    "ｺｰｽﾞｨﾝ",
    "ﾊﾟwwwﾃﾞｨ",
    "ｱwﾒｲ",
    "ｺﾝﾌﾙｰｧ",
    "ﾊwﾒｲｯ",
    "ﾙｰﾝ",
    "ｸﾗｷﾓ",
    "ﾅﾅｧ",
    "ﾄwｷｨｨ",
)


def normalize_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def compact_lyric(text: str) -> str:
    normalized = normalize_text(text).replace("w", "")
    return "".join(char for char in normalized if char.isalnum())


def compact_song_text(text: str) -> str:
    normalized = normalize_text(text).replace("@", "a").replace("∀", "a")
    return "".join(char for char in normalized if char.isalnum())


def detect_music_tags(content: str) -> list[str]:
    normalized = normalize_text(content)
    found = []
    if "maimai" in normalized:
        found.append("official_washer")
        found.append("gekimai")
    if "洗濯機" in normalized:
        found.append("maimai_washer")
    if any(phrase in normalized for phrase in ("オンゲキ", "chunithm", "チュウニズム")):
        if "gekimai" not in found:
            found.append("gekimai")
    if "コンスィーヤ" in normalized:
        found.append("folern")
    if "ズォールヒ" in normalized:
        found.append("rhythm_anthem")
    if "さいたま2000" in normalized:
        found.append("saitama_meal")

    song_text = compact_song_text(content)
    for first_aliases, second_aliases in XI_SONG_PAIRS:
        first_found = any(
            compact_song_text(alias) in song_text for alias in first_aliases
        )
        second_found = any(
            compact_song_text(alias) in song_text for alias in second_aliases
        )
        if first_found and second_found:
            found.append("xi_deleted")
            break

    compact = compact_lyric(content)
    cursor = 0
    matched_markers = 0
    for marker in FOLERN_LYRIC_MARKERS:
        marker = compact_lyric(marker)
        position = compact.find(marker, cursor)
        if position < 0:
            break
        cursor = position + len(marker)
        matched_markers += 1
    if matched_markers == len(FOLERN_LYRIC_MARKERS):
        found.append("folern_full")
        if "folern" not in found:
            found.append("folern")
    return found


class MusicTagsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db_pool = None

    async def cog_load(self):
        self.db_pool = await get_pool(self.bot)
        async with self.db_pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS sakura_music_tag_unlocks (
                    guild_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    tag_id TEXT NOT NULL,
                    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (guild_id, user_id, tag_id)
                )
            """)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.bot or not message.content:
            return
        settings = self.bot.get_cog("SettingsCog")
        if not settings or not await settings.is_feature_enabled(message.guild.id, "music_tags"):
            return

        matched_tags = detect_music_tags(message.content)
        if not matched_tags:
            return

        newly_unlocked: list[tuple[str, int]] = []
        async with self.db_pool.acquire() as conn:
            for tag_id in matched_tags:
                async with conn.transaction():
                    await conn.fetchval(
                        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                        f"{message.guild.id}:music:{tag_id}",
                    )
                    inserted = await conn.fetchval("""
                        INSERT INTO sakura_music_tag_unlocks (guild_id, user_id, tag_id)
                        VALUES ($1, $2, $3)
                        ON CONFLICT DO NOTHING
                        RETURNING tag_id
                    """, message.guild.id, message.author.id, tag_id)
                    if inserted:
                        ordinal = await conn.fetchval("""
                            SELECT COUNT(*) FROM sakura_music_tag_unlocks
                            WHERE guild_id=$1 AND tag_id=$2
                        """, message.guild.id, tag_id)
                        newly_unlocked.append((tag_id, ordinal))

        if newly_unlocked:
            await self._send_unlock_notice(message, newly_unlocked)

    async def _send_unlock_notice(
        self, message: discord.Message, unlocks: list[tuple[str, int]]
    ):
        settings = self.bot.get_cog("SettingsCog")
        if not settings:
            return
        config = await settings.get_music_tag_config(message.guild.id)
        channel_id = config.get("channel_id")
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is None and channel_id:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                logger.exception("音ゲータグ通知先を取得できません: %s", channel_id)
                return
        if channel is None or not hasattr(channel, "send"):
            return

        member_count = sum(not member.bot for member in message.guild.members)
        for tag_id, ordinal in unlocks:
            name, condition, emoji = MUSIC_TAGS[tag_id]
            embed = discord.Embed(
                title=f"{emoji} 実績解除：{name}",
                description=f"{message.author.mention}\n*達成条件：{condition}*",
                color=discord.Color.gold(),
            )
            embed.set_thumbnail(url=message.author.display_avatar.url)
            percentage = ordinal / member_count * 100 if member_count else 0
            embed.add_field(name="取得率", value=f"{percentage:.1f}%", inline=True)
            embed.set_footer(text=f"このサーバーで{ordinal}人目の達成者")
            try:
                await channel.send(embed=embed)
            except discord.HTTPException:
                logger.exception(
                    "音ゲータグ獲得通知の送信に失敗しました (guild=%s, tag=%s)",
                    message.guild.id, tag_id,
                )

async def setup(bot: commands.Bot):
    await bot.add_cog(MusicTagsCog(bot))
