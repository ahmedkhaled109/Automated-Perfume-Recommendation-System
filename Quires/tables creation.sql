

CREATE TABLE perfumes (
"SKU" INT PRIMARY KEY ,
"اسم الصنف عند جوهرة الطيب" NVARCHAR(200),
"اسم العطر الأصلي بالعربي" NVARCHAR(500),
"اسم العطر الأصلي بالإنجليزي" NVARCHAR(500),
"نوع العطر" NVARCHAR(50),
"مناسبة العطر" NVARCHAR(100),
"الجنس" NVARCHAR(100)
)


GO

CREATE TABLE ingredients (
"رقم المكون" INT PRIMARY KEY,
"اسم المكون" NVARCHAR(100)
)

GO

CREATE TABLE perfumes_ingredients (
"SKU" INT,
"رقم المكون" INT,
FOREIGN KEY ("SKU") REFERENCES perfumes("SKU"),
FOREIGN KEY ("رقم المكون") REFERENCES ingredients("رقم المكون"),
PRIMARY KEY ("SKU","رقم المكون")
)


GO

CREATE TABLE orders (
"Created ID" INT IDENTITY(1,1) PRIMARY KEY,
"رقم الطلب" INT,
"تاريخ الطلب" DATE,
"اسم العميل" NVARCHAR(100),
"الجوال" NVARCHAR(50),
"المدينة" NVARCHAR(50),
"مناسبة العطر" NVARCHAR(100),
"الجنس" NVARCHAR(100),
"المكونات" NVARCHAR(MAX),
"التركيز" NVARCHAR(50),
"الاسم على الزجاجة" NVARCHAR(100)
)

GO



CREATE TABLE orders_ingredients(
"Created ID" INT ,
"رقم الطلب" INT,
"رقم المكون" INT,
CONSTRAINT fk_name FOREIGN KEY ("Created ID") REFERENCES orders("Created ID"),
CONSTRAINT constraint_name FOREIGN KEY ("رقم المكون") REFERENCES ingredients("رقم المكون"),
CONSTRAINT PK_orders_ingredients PRIMARY KEY([Created ID], [رقم المكون]),
)

GO

CREATE TABLE customers (
"اسم العميل" NVARCHAR(100),
"الجوال" NVARCHAR(50),
"المدينة" NVARCHAR(50)
)


GO

CREATE TABLE final (
"Created ID" INT,
"SKU" INT,
"score" float,
CONSTRAINT C1 FOREIGN KEY ("Created ID") REFERENCES orders("Created ID"),
CONSTRAINT C2 FOREIGN KEY ("SKU") REFERENCES perfumes("SKU"),
PRIMARY KEY ("Created ID","SKU")
)


GO


CREATE TABLE processed_files (
    file_name NVARCHAR(255) PRIMARY KEY,
    processed_date DATETIME NOT NULL
)






