"""Update the Bengali catalog with the Phase 3 administration strings.

Run from the repository root:

    python scripts/update_bn_translations.py
"""

from pathlib import Path

from babel.messages.pofile import read_po, write_po

PO_PATH = Path("app/translations/bn/LC_MESSAGES/messages.po")

TRANSLATIONS = {
    "Location created.": "লোকেশন তৈরি হয়েছে।",
    "Location not found.": "লোকেশন পাওয়া যায়নি।",
    "Location updated.": "লোকেশন হালনাগাদ হয়েছে।",
    "Location status updated.": "লোকেশনের অবস্থা হালনাগাদ হয়েছে।",
    "Pair created.": "জোড়া তৈরি হয়েছে।",
    "Pair not found.": "জোড়া পাওয়া যায়নি।",
    "Pair updated.": "জোড়া হালনাগাদ হয়েছে।",
    "Pair status updated.": "জোড়ার অবস্থা হালনাগাদ হয়েছে।",
    "Player created.": "খেলোয়াড় তৈরি হয়েছে।",
    "Player not found.": "খেলোয়াড় পাওয়া যায়নি।",
    "Player updated.": "খেলোয়াড় হালনাগাদ হয়েছে।",
    "Player status updated.": "খেলোয়াড়ের অবস্থা হালনাগাদ হয়েছে।",
    "Default sports and categories seeded.": "ডিফল্ট খেলা ও ক্যাটাগরি সিড করা হয়েছে।",
    "Sport updated.": "খেলা হালনাগাদ হয়েছে।",
    "Category created.": "ক্যাটাগরি তৈরি হয়েছে।",
    "Category updated.": "ক্যাটাগরি হালনাগাদ হয়েছে।",
    "Team created.": "দল তৈরি হয়েছে।",
    "Team not found.": "দল পাওয়া যায়নি।",
    "Team updated.": "দল হালনাগাদ হয়েছে।",
    "Team status updated.": "দলের অবস্থা হালনাগাদ হয়েছে।",
    "Player added to the roster.": "খেলোয়াড় দলভুক্ত হয়েছে।",
    "Roster member not found.": "দলের সদস্য পাওয়া যায়নি।",
    "Roster member updated.": "দলের সদস্য হালনাগাদ হয়েছে।",
    "Player removed from the roster.": "খেলোয়াড় দল থেকে সরানো হয়েছে।",
    "Venue created.": "ভেন্যু তৈরি হয়েছে।",
    "Venue not found.": "ভেন্যু পাওয়া যায়নি।",
    "Venue updated.": "ভেন্যু হালনাগাদ হয়েছে।",
    "Venue status updated.": "ভেন্যুর অবস্থা হালনাগাদ হয়েছে।",
    "Locations": "লোকেশন",
    "Venues": "ভেন্যু",
    "Sports": "খেলা",
    "Teams": "দল",
    "Players": "খেলোয়াড়",
    "Pairs": "জোড়া",
    "Edit location": "লোকেশন সম্পাদনা",
    "Add location": "লোকেশন যোগ করুন",
    "Back to locations": "লোকেশন তালিকায় ফিরে যান",
    "Save location": "লোকেশন সংরক্ষণ করুন",
    "Community": "কমিউনিটি",
    "Build the division, district, upazila, union, and village hierarchy.": "বিভাগ, জেলা, উপজেলা, ইউনিয়ন ও গ্রামের শ্রেণিবিন্যাস তৈরি করুন।",
    "Location name": "লোকেশনের নাম",
    "Type": "ধরন",
    "All types": "সব ধরন",
    "Name": "নাম",
    "Parent": "প্যারেন্ট",
    "Code": "কোড",
    "Change this location’s status?": "এই লোকেশনের অবস্থা পরিবর্তন করবেন?",
    "Archive": "আর্কাইভ করুন",
    "No locations yet.": "এখনো কোনো লোকেশন নেই।",
    "Add a division first, then build the hierarchy beneath it.": "প্রথমে একটি বিভাগ যোগ করুন, তারপর এর নিচে শ্রেণিবিন্যাস তৈরি করুন।",
    "Edit pair": "জোড়া সম্পাদনা",
    "Add pair": "জোড়া যোগ করুন",
    "Choose two different active players. Leave the name blank to generate one.": "দুইজন ভিন্ন সক্রিয় খেলোয়াড় বেছে নিন। নাম খালি রাখলে স্বয়ংক্রিয়ভাবে তৈরি হবে।",
    "Back to pairs": "জোড়া তালিকায় ফিরে যান",
    "Save pair": "জোড়া সংরক্ষণ করুন",
    "Reusable doubles pairs. Tournament entries are added in the next phase.": "পুনঃব্যবহারযোগ্য ডাবলস জোড়া। টুর্নামেন্ট এন্ট্রি পরের ধাপে যোগ হবে।",
    "Pair name": "জোড়ার নাম",
    "All statuses": "সব অবস্থা",
    "Withdrawn": "প্রত্যাহৃত",
    "Pair": "জোড়া",
    "Player A": "খেলোয়াড় এ",
    "Player B": "খেলোয়াড় বি",
    "Change this pair’s status?": "এই জোড়ার অবস্থা পরিবর্তন করবেন?",
    "No pairs yet.": "এখনো কোনো জোড়া নেই।",
    "Create a doubles pair from two player profiles.": "দুইজন খেলোয়াড়ের প্রোফাইল থেকে একটি ডাবলস জোড়া তৈরি করুন।",
    "Edit player": "খেলোয়াড় সম্পাদনা",
    "Add player": "খেলোয়াড় যোগ করুন",
    "Contact details are private and never shown on the public profile.": "যোগাযোগের তথ্য ব্যক্তিগত এবং পাবলিক প্রোফাইলে কখনো দেখানো হয় না।",
    "Back to players": "খেলোয়াড় তালিকায় ফিরে যান",
    "Current photo": "বর্তমান ছবি",
    "Public profile": "পাবলিক প্রোফাইল",
    "Save player": "খেলোয়াড় সংরক্ষণ করুন",
    "Reusable player profiles for teams, singles, and doubles.": "দল, একক ও দ্বৈতের জন্য পুনঃব্যবহারযোগ্য খেলোয়াড় প্রোফাইল।",
    "Name or nickname": "নাম বা ডাকনাম",
    "Sport": "খেলা",
    "All sports": "সব খেলা",
    "Player": "খেলোয়াড়",
    "Public": "পাবলিক",
    "Yes": "হ্যাঁ",
    "No": "না",
    "Change this player’s status?": "এই খেলোয়াড়ের অবস্থা পরিবর্তন করবেন?",
    "No players yet.": "এখনো কোনো খেলোয়াড় নেই।",
    "Add a player profile once, then reuse it across teams and competitions.": "একবার খেলোয়াড় প্রোফাইল যোগ করুন, তারপর দল ও প্রতিযোগিতায় পুনঃব্যবহার করুন।",
    "Edit category": "ক্যাটাগরি সম্পাদনা",
    "Add category": "ক্যাটাগরি যোগ করুন",
    "Categories define the participant type and default players per side.": "ক্যাটাগরি অংশগ্রহণকারীর ধরন ও প্রতি পক্ষে ডিফল্ট খেলোয়াড় নির্ধারণ করে।",
    "Back to sports": "খেলা তালিকায় ফিরে যান",
    "Save category": "ক্যাটাগরি সংরক্ষণ করুন",
    "Edit sport": "খেলা সম্পাদনা",
    "Sport codes are fixed because each one maps to a scoring engine.": "খেলার কোড নির্দিষ্ট, কারণ প্রতিটি একটি স্কোরিং ইঞ্জিনের সাথে যুক্ত।",
    "Save sport": "খেলা সংরক্ষণ করুন",
    "Competition setup": "প্রতিযোগিতা সেটআপ",
    "Sports and categories": "খেলা ও ক্যাটাগরি",
    "Seed defaults": "ডিফল্ট সিড করুন",
    "Category": "ক্যাটাগরি",
    "Participant": "অংশগ্রহণকারী",
    "Players per side": "প্রতি পক্ষে খেলোয়াড়",
    "No categories yet for this sport.": "এই খেলার জন্য এখনো কোনো ক্যাটাগরি নেই।",
    "No sports configured.": "কোনো খেলা কনফিগার করা নেই।",
    "Seed the default football, cricket, and badminton categories to begin.": "শুরু করতে ডিফল্ট ফুটবল, ক্রিকেট ও ব্যাডমিন্টন ক্যাটাগরি সিড করুন।",
    "Edit team": "দল সম্পাদনা",
    "Add team": "দল যোগ করুন",
    "Contact details stay private. The roster is managed separately.": "যোগাযোগের তথ্য ব্যক্তিগত থাকে। দলের সদস্য তালিকা আলাদাভাবে পরিচালিত হয়।",
    "Manage roster": "সদস্য তালিকা পরিচালনা করুন",
    "Back to teams": "দল তালিকায় ফিরে যান",
    "Current logo": "বর্তমান লোগো",
    "Save team": "দল সংরক্ষণ করুন",
    "Team profiles, colors, managers, and rosters.": "দলের প্রোফাইল, রং, ম্যানেজার ও সদস্য তালিকা।",
    "Team name or short name": "দলের নাম বা সংক্ষিপ্ত নাম",
    "Team": "দল",
    "Manager": "ম্যানেজার",
    "Roster": "সদস্য তালিকা",
    "Change this team’s status?": "এই দলের অবস্থা পরিবর্তন করবেন?",
    "No teams yet.": "এখনো কোনো দল নেই।",
    "Create a team, then add its players from the roster page.": "একটি দল তৈরি করুন, তারপর সদস্য তালিকা পৃষ্ঠা থেকে খেলোয়াড় যোগ করুন।",
    "roster": "সদস্য তালিকা",
    "Team roster": "দলের সদস্য তালিকা",
    "Add players, assign jersey numbers, and choose the captain.": "খেলোয়াড় যোগ করুন, জার্সি নম্বর দিন এবং অধিনায়ক নির্বাচন করুন।",
    "Add a player": "খেলোয়াড় যোগ করুন",
    "Captain": "অধিনায়ক",
    "Vice-captain": "সহ-অধিনায়ক",
    "Add to roster": "সদস্য তালিকায় যোগ করুন",
    "Jersey": "জার্সি",
    "Position": "পজিশন",
    "Remove this player from the roster?": "এই খেলোয়াড়কে সদস্য তালিকা থেকে সরাবেন?",
    "Remove": "সরান",
    "No players on the roster yet.": "সদস্য তালিকায় এখনো কোনো খেলোয়াড় নেই।",
    "Edit roster member": "সদস্য সম্পাদনা",
    "Back to roster": "সদস্য তালিকায় ফিরে যান",
    "Save roster member": "সদস্য সংরক্ষণ করুন",
    "Edit venue": "ভেন্যু সম্পাদনা",
    "Add venue": "ভেন্যু যোগ করুন",
    "A venue may host more than one sport.": "একটি ভেন্যু একাধিক খেলা আয়োজন করতে পারে।",
    "Back to venues": "ভেন্যু তালিকায় ফিরে যান",
    "Current photograph": "বর্তমান ছবি",
    "Save venue": "ভেন্যু সংরক্ষণ করুন",
    "Fields, grounds, courts, and halls that host local matches.": "স্থানীয় ম্যাচ আয়োজনকারী মাঠ, গ্রাউন্ড, কোর্ট ও হল।",
    "Venue or address": "ভেন্যু বা ঠিকানা",
    "Location": "অবস্থান",
    "All locations": "সব অবস্থান",
    "Venue": "ভেন্যু",
    "Change this venue’s status?": "এই ভেন্যুর অবস্থা পরিবর্তন করবেন?",
    "No venues yet.": "এখনো কোনো ভেন্যু নেই।",
    "Add a field or court and connect it to a location.": "একটি মাঠ বা কোর্ট যোগ করুন এবং অবস্থানের সাথে সংযুক্ত করুন।",
    "A division has no parent. Villages and localities belong to a union or ward.": "বিভাগের কোনো প্যারেন্ট থাকে না। গ্রাম ও লোকালিটি ইউনিয়ন বা ওয়ার্ডের অধীন।",
    "The three scoring engines are football, cricket, and badminton. Categories are configurable.": "তিনটি স্কোরিং ইঞ্জিন হলো ফুটবল, ক্রিকেট ও ব্যাডমিন্টন। ক্যাটাগরি কনফিগারযোগ্য।",
}


def main() -> None:
    with PO_PATH.open("rb") as file:
        catalog = read_po(file)

    for message in catalog:
        if message.id == "":
            continue
        if message.id in TRANSLATIONS:
            message.string = TRANSLATIONS[message.id]
            message.flags.discard("fuzzy")

    missing = []
    for message in catalog:
        if message.id == "":
            continue
        if "fuzzy" in message.flags or not message.string:
            missing.append(message.id)

    if missing:
        raise SystemExit(
            "Untranslated messages remain:\n" + "\n".join(f"- {item}" for item in missing)
        )

    with PO_PATH.open("wb") as file:
        write_po(file, catalog)

    print(f"Updated {len(TRANSLATIONS)} Bengali translations.")


if __name__ == "__main__":
    main()
