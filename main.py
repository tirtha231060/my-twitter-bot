from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler

# ==================== কনফিগারেশন ====================
TELEGRAM_BOT_TOKEN = "8751974507:AAEPidkqHshrUpczQLLbunijJ0je4bSgtFU"  # BotFather থেকে পাওয়া টোকেন
ADMIN_ID = 8595486005  # @userinfobot থেকে পাওয়া আপনার নিজের আইডি
# =====================================================================

# মেমোরি ডাটাবেজ
recent_tweets = []      # গ্রুপে অ্যাপ্রুভ হওয়া শেষ ৩টি আসল টুইট লিঙ্ক
pending_links = {}      # ইউজারদের সাময়িক আটকে রাখা লিঙ্ক {user_id: "current_link"}
user_click_track = {}   # কে কোন বাটনে ক্লিক করল {user_id: set(clicked_button_indexes)}
banned_users = set()    # ব্যান হওয়া ইউজারদের আইডি

# গ্রুপ মেসেজ হ্যান্ডলার (টুইটার লিঙ্ক ফিল্টার)
async def handle_group_links(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message_text = update.message.text
    user_id = update.message.from_user.id
    user_name = update.message.from_user.first_name
    
    if user_id in banned_users:
        await update.message.delete()
        return

    # মেসেজে টুইটার বা এক্স এর লিঙ্ক আছে কি না চেক
    if "twitter.com" in message_text or "x.com" in message_text:
        # মূল লিঙ্কটি ডিলিট করে ব্যাকআপে রাখা
        await update.message.delete()
        pending_links[user_id] = message_text
        user_click_track[user_id] = set() # ক্লিক কাউন্টার শূন্য করা

        # যদি গ্রুপে একদম প্রথম লিঙ্ক হয় (আগে কোনো টাস্ক নেই)
        if not recent_tweets:
            recent_tweets.append(message_text)
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=f"✅ গ্রুপের প্রথম লিঙ্ক হিসেবে @{update.message.from_user.username} এর লিঙ্কটি সরাসরি অ্যাপ্রুভ করা হলো!"
            )
            return

        # আগের টুইটগুলো দিয়ে বাটন তৈরি করা
        keyboard = []
        for index, tweet_link in enumerate(recent_tweets):
            keyboard.append([InlineKeyboardButton(f"🔗 {index+1} নম্বর টুইট ওপেন করুন", url=tweet_link, callback_data=f"click_{index}")])
        
        # ভেরিফাই করার ফাইনাল বাটন
        keyboard.append([InlineKeyboardButton("🟢 Verify & Post 🟢", callback_data="verify_submit")])
        reply_markup = InlineKeyboardMarkup(keyboard)

        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"👋 হ্যালো {user_name}!\nআপনার লিঙ্কটি পোস্ট করতে আগের {len(recent_tweets)}টি টুইটে লাইক/রিটুইট করুন। নিচের বাটনগুলোতে ক্লিক করে কাজ শেষ হলে ভেরিফাই চাপুন:",
            reply_markup=reply_markup
        )

# বাটন ক্লিকের রেসপন্স ও ট্র্যাকিং
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    data = query.data

    # অ্যাডমিন প্যানেল হ্যান্ডলিং
    if data.startswith("admin_"):
        if user_id != ADMIN_ID:
            await query.answer("❌ আপনার এই এক্সেস নেই!", show_alert=True)
            return
        await query.answer()
        if data == "admin_stats":
            await query.message.edit_text(f"📊 **বটের লাইভ রিপোর্ট:**\n\n📌 একটিভ টাস্ক লিঙ্ক: {len(recent_tweets)} টি\n🚫 মোট ব্যান ইউজার: {len(banned_users)} জন")
        elif data == "admin_clear":
            recent_tweets.clear()
            await query.message.edit_text("✅ গ্রুপের আগের সকল টাস্ক হিস্টোরি মুছে দেওয়া হয়েছে!")
        return

    # ইউজার ট্র্যাকিং হ্যান্ডলিং
    if user_id not in pending_links:
        await query.answer("❌ আপনার কোনো পেন্ডিং লিঙ্ক নেই! নতুন করে গ্রুপে লিঙ্ক দিন।", show_alert=True)
        return

    # ইউজার কোন লিঙ্কে ক্লিক করল তা সেভ করা
    if data.startswith("click_"):
        index = int(data.split("_")[1])
        user_click_track[user_id].add(index)
        await query.answer("টুইট ওপেন হয়েছে! লাইক ও রিটুইট দিয়ে গ্রুপে ব্যাক আসুন।", show_alert=True)

    # ভেরিফাই বাটন চেক
    elif data == "verify_submit":
        required_clicks = len(recent_tweets)
        actual_clicks = len(user_click_track.get(user_id, set()))

        # যদি সব বাটনে ক্লিক না করে থাকে
        if actual_clicks < required_clicks:
            await query.answer(f"⚠️ আপনি সবকটি লিঙ্ক ওপেন করেননি! ({actual_clicks}/{required_clicks} সম্পন্ন)", show_alert=True)
            return

        # সব ক্লিক সফল হলে লিঙ্ক পোস্ট করা
        await query.answer("✅ ভেরিফিকেশন সফল!")
        user_link = pending_links[user_id]
        
        # গ্রুপে আসল লিঙ্ক পাবলিশ করা
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"📣 **New Engagement Link!**\n👤 মেম্বার: {query.from_user.mention_html()}\n\n🔗 লিঙ্ক: {user_link}",
            parse_mode="HTML"
        )

        # গ্লোবাল টাস্ক লিস্ট আপডেট (সর্বোচ্চ ৩টি রাখা)
        recent_tweets.append(user_link)
        if len(recent_tweets) > 3:
            recent_tweets.pop(0)

        # মেমোরি খালি করা
        del pending_links[user_id]
        del user_click_track[user_id]
        
        # টাস্ক দেওয়ার মেসেজটি ডিলিট করে দেওয়া
        await query.message.delete()

# ==================== অ্যাডমিন কমান্ড (/admin) ====================
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.from_user.id != ADMIN_ID:
        return

    keyboard = [
        [InlineKeyboardButton("📊 বটের স্ট্যাটাস (Stats)", callback_data="admin_stats")],
        [InlineKeyboardButton("🧹 টাস্ক লিস্ট ক্লিয়ার করুন", callback_data="admin_clear")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("⚙️ বটের ইন-চ্যাট অ্যাডমিন প্যানেল:", reply_markup=reply_markup)

# মেইন ফাংশন (বট স্টার্ট)
def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_group_links))
    
    print("বটটি সফলভাবে চালু হয়েছে...")
    app.run_polling()

if __name__ == "__main__":
    main()
